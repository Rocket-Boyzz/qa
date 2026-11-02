"""test-cases/dashboard.feature의 @API 시나리오 중 backend에 구현된 것(TC-DASH-003·004·005·006, AC-09)을 실행한다(ROC-74).

.feature 원본을 복사하지 않고 그대로 읽는다(ADR-024). backend가 아직 구현하지 않은 시나리오(@todo)는 conftest가 건너뛴다.
상품 A는 기업 가입 → 등록 건·수정본 → 진열 요청 → 운영자 승인 API로 진열하고, 조회 이벤트는 POST /events, 구매는 POST /virtual-orders로
만든 뒤 metrics API 응답을 확인한다. 소비자는 연령대·성별만 가진 새 계정이다.

한계: 배경의 "2026-10-26부터 진열 중이다"는 날짜를 맞출 수 없다. 진열일은 승인한 시각이라 실행한 날이 된다. 이 시나리오들의 지표는 운영 기간
안의 이벤트 개수만 보므로 날짜는 결과에 영향이 없다. 날짜가 결과를 가르는 시나리오(TC-DASH-007·008)는 이 파일에 연결하지 않는다.
"""
from decimal import Decimal

from pytest_bdd import given, parsers, scenarios, then, when

from support import api, list_new_product, new_event, place_order, post_events, signup_company, signup_consumer

scenarios("../test-cases/dashboard.feature")


class World:
    """시나리오 하나의 상태. 기업 K, 상품 A, 소비자들, 마지막 대시보드 응답."""

    def __init__(self, company_token, product):
        self.company_token = company_token
        self.product = product
        self.consumers = {}  # 소비자 별칭(C1…) → 가입 정보
        self.viewers = []  # "그중 ~명"이 가리키는 고유 조회자(앞 문장이 만든 순서)
        self.buyers = []  # 고유 구매자
        self.purchase_events = 0  # 지금까지 만든 구매 이벤트 수
        self.response = None

    def view(self, consumer, times=1):
        events = [new_event("product_view", self.product["id"], self.product["price"]) for _ in range(times)]
        assert post_events(consumer["accessToken"], events).status_code == 202

    def purchase(self, consumer):
        """가상 구매 이벤트 1건. 가상 주문 1건(수량 1)이 구매 이벤트 1건을 만든다."""
        assert place_order(consumer["accessToken"], self.product["id"], 1).status_code == 201
        self.purchase_events += 1

    def new_viewer(self):
        consumer = signup_consumer("20대", "여")
        self.view(consumer)
        self.viewers.append(consumer)

    def core(self, key):
        body = self.metrics()
        return body["core"][key]

    def metrics(self):
        assert self.response.status_code == 200, self.response.text
        return self.response.json()


# ---- Given ----

@given(parsers.parse("기업 {company}의 상품 {product}가 {date}부터 진열 중이다"), target_fixture="world")
def listed_product(company, product, date):
    token = signup_company()["accessToken"]
    return World(token, list_new_product(token))


@given(parsers.parse("상품 {product}에 다음 이벤트가 저장돼 있고"))
def events_stored(world, datatable):
    for alias, event_type, times in datatable[1:]:  # 첫 줄은 열 이름(소비자, 이벤트 종류, 횟수)
        consumer = world.consumers.setdefault(alias, signup_consumer("20대", "여"))
        for _ in range(int(times)):
            if event_type == "virtual_purchase":
                world.purchase(consumer)
            else:
                world.view(consumer)


@given(parsers.parse("상품 {product}의 고유 조회자가 {count:d}명이고"))
def unique_viewers(world, count):
    for _ in range(count):
        world.new_viewer()


@given(parsers.parse("그중 {count:d}명이 가상 구매를 했고"))
def some_viewers_purchased(world, count):
    assert len(world.viewers) >= count, "앞 문장이 만든 고유 조회자가 모자란다"
    for consumer in world.viewers[:count]:
        world.purchase(consumer)
        world.buyers.append(consumer)


@given(parsers.parse("그중 {count:d}명은 가상 구매를 {times:d}번 했다"))
def some_buyers_purchased_repeatedly(world, count, times):
    # 앞 문장에서 이미 1번씩 샀으므로 모자란 횟수만 더한다.
    for consumer in world.buyers[:count]:
        for _ in range(times - 1):
            world.purchase(consumer)


@given(parsers.parse("가상 구매 이벤트는 모두 {total:d}건이다"))
def purchase_events_total(world, total):
    # 앞 문장의 구매자가 돌아가며 다시 사서 합계를 맞춘다. 고유 구매자는 늘지 않는다.
    assert world.buyers and total >= world.purchase_events
    for i in range(total - world.purchase_events):
        world.purchase(world.buyers[i % len(world.buyers)])


@given(parsers.parse("장바구니 담기 이벤트가 {count:d}건 있다"))
def cart_add_events(world, count):
    # 조회도 구매도 하지 않은 새 소비자가 1건씩 한다. cart_add를 조회·구매로 세면 고유 조회자·구매자가 늘어 전환율이 달라진다.
    for _ in range(count):
        consumer = signup_consumer("20대", "여")
        event = new_event("cart_add", world.product["id"], world.product["price"])
        assert post_events(consumer["accessToken"], [event]).status_code == 202


# ---- When ----

@when(parsers.parse("기업 {company}가 상품 {product}의 대시보드를 조회하면"))
def read_dashboard(world):
    world.response = api("GET", f"/company/products/{world.product['id']}/metrics", token=world.company_token)


# ---- Then ----

@then(parsers.parse("조회 수는 {views:d}이고 고유 조회자 수는 {unique:d}이다"))
def view_counts(world, views, unique):
    assert (world.core("views"), world.core("uniqueViewers")) == (views, unique)


@then(parsers.parse("가상 구매 수는 {purchases:d}이고 고유 가상 구매자 수는 {unique:d}다"))
def purchase_counts(world, purchases, unique):
    assert (world.core("purchases"), world.core("uniqueBuyers")) == (purchases, unique)


@then(parsers.parse("가상 구매 수는 {purchases:d}다"))
def purchase_count(world, purchases):
    assert world.core("purchases") == purchases


@then(parsers.parse("가상 구매 전환율은 {percent:d}%다"))
def conversion_rate_percent(world, percent):
    # 응답은 0~1 비율이고 문장은 퍼센트다. 응답 × 100과 비교한다(0.15 = 15%).
    rate = world.metrics()["conversionRate"]
    assert rate is not None
    assert Decimal(str(rate)) * 100 == percent


@then("응답에 장바구니 관련 지표가 없다")
def no_cart_metrics(world):
    keys = []

    def collect(node):
        if isinstance(node, dict):
            for key, value in node.items():
                keys.append(key)
                collect(value)
        elif isinstance(node, list):
            for value in node:
                collect(value)

    collect(world.metrics())
    assert keys, "응답 키가 없다"
    assert not [key for key in keys if "cart" in key.lower()]
