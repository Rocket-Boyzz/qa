"""test-cases/dashboard.feature의 @API 시나리오 중 backend에 구현된 것(TC-DASH-003·004·005·006, AC-09, TC-DASH-007 KST 경계)을 실행한다(ROC-74).

.feature 원본을 복사하지 않고 그대로 읽는다(ADR-024). backend가 아직 구현하지 않은 시나리오(@todo)는 conftest가 건너뛴다.
상품 A는 기업 가입 → 등록 건·수정본 → 진열 요청 → 운영자 승인 API로 진열하고, 조회 이벤트는 POST /events, 구매는 POST /virtual-orders로
만든 뒤 metrics API 응답을 확인한다. 소비자는 연령대·성별만 가진 새 계정이다.

날짜: 배경의 "2026-10-26부터 진열 중이다"는 진열일이 승인한 날이라 API로 맞출 수 없다. 데이터 준비에 한해 DB로 product.listedAt을
그 날짜 10:00(KST)로 앞당긴다. TC-DASH-007은 2026-11-01 같은 과거 시각 이벤트가 운영 기간(진열일~오늘) 안에 들어와야 하기 때문이다.
이벤트는 POST /events가 과거 occurredAt을 받으므로 API로 넣고, 검증 대상인 지표·추이는 모두 metrics API 응답으로 확인한다.

구매 시각: POST /virtual-orders는 구매 이벤트의 occurredAt을 서버 현재 시각으로 정한다. TC-DASH-008처럼 구매일이 정해진 시나리오는 데이터 준비에 한해
주문 API로 만든 구매 이벤트의 occurredAt만 DB에서 그 시각으로 고친다(주문·이벤트 행은 API가 만든 그대로).
많은 소비자(2000명)가 필요한 시나리오는 가입·조회를 스레드 8개로 병렬 호출한다(DB로 직접 넣지 않아 가입 규칙을 우회하지 않는다).
"오늘이 ~이고": backend 시계(Clock.systemUTC)를 테스트에서 바꿀 수 없어, 실제 오늘이 그 날짜보다 이르면 건너뛴다(그날 이후에는 저절로 실행된다).
"""
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from support import api, list_new_product, new_event, place_order, post_events, signup_company, signup_consumer

scenarios("../test-cases/dashboard.feature")

KST = timezone(timedelta(hours=9))
AGE_GROUPS = ["10대", "20대", "30대", "40대", "50대+"]
GENDERS = ["여", "남"]
LISTED_HOUR_KST = 10


class World:
    """시나리오 하나의 상태. 기업 K, 상품 A, 소비자들, 마지막 대시보드 응답."""

    def __init__(self, company_token, product, db):
        self.company_token = company_token
        self.product = product
        self.db = db
        self.consumers = {}  # 소비자 별칭(C1…) → 가입 정보
        self.viewers = []  # "그중 ~명"이 가리키는 고유 조회자(앞 문장이 만든 순서)
        self.buyers = []  # 고유 구매자
        self.purchase_events = 0  # 지금까지 만든 구매 이벤트 수
        self.timed_views = 0  # "조회 이벤트 N건이 ~에 발생했고"로 만든 조회 수
        self.response = None
        self.trends = {}  # 추이 단위(day·week) → metrics 응답

    def view(self, consumer, times=1, occurred_at=None):
        events = [new_event("product_view", self.product["id"], self.product["price"], occurred_at)
                  for _ in range(times)]
        assert post_events(consumer["accessToken"], events).status_code == 202

    def purchase(self, consumer):
        """가상 구매 이벤트 1건. 가상 주문 1건(수량 1)이 구매 이벤트 1건을 만든다."""
        assert place_order(consumer["accessToken"], self.product["id"], 1).status_code == 201
        self.purchase_events += 1

    def new_viewers(self, count, age_group="20대", gender="여", occurred_at=None):
        """연령대·성별이 같은 새 소비자 count명을 가입시켜 각자 상품을 1번 조회하게 한다(병렬)."""
        def one(_):
            consumer = signup_consumer(age_group, gender)
            self.view(consumer, occurred_at=occurred_at)
            return consumer

        with ThreadPoolExecutor(max_workers=8) as pool:
            self.viewers.extend(pool.map(one, range(count)))

    def purchase_at(self, consumer, moment):
        """가상 구매 1건을 만들고 구매 이벤트의 occurredAt을 moment로 고친다(위 docstring의 데이터 준비 예외)."""
        response = place_order(consumer["accessToken"], self.product["id"], 1)
        assert response.status_code == 201, response.text
        self.db.execute('update "behaviorEvent" set "occurredAt" = %s where "virtualOrderId" = %s',
                        (moment, response.json()["id"]))
        self.purchase_events += 1

    def trend(self, unit, **params):
        response = api("GET", f"/company/products/{self.product['id']}/metrics", token=self.company_token,
                       params={"unit": unit, **params})
        assert response.status_code == 200, response.text
        return response.json()

    def core(self, key):
        body = self.metrics()
        return body["core"][key]

    def metrics(self):
        assert self.response.status_code == 200, self.response.text
        return self.response.json()


# ---- Given ----

@given(parsers.parse("기업 {company}의 상품 {product}가 {date}부터 진열 중이다"), target_fixture="world")
def listed_product(db, company, product, date):
    token = signup_company()["accessToken"]
    world = World(token, list_new_product(token), db)
    listed_at = datetime.fromisoformat(date).replace(hour=LISTED_HOUR_KST, tzinfo=KST)
    db.execute('update product set "listedAt" = %s where id = %s', (listed_at, world.product["id"]))
    return world


@given(parsers.parse("상품 {product}에 다음 이벤트가 저장돼 있고"))
def events_stored(world, datatable):
    if datatable[0][1] == "조회한 날":  # TC-DASH-008 표(소비자, 조회한 날, 구매한 날)
        return funnel_events_stored(world, datatable[1:])
    for alias, event_type, times in datatable[1:]:  # 첫 줄은 열 이름(소비자, 이벤트 종류, 횟수)
        consumer = world.consumers.setdefault(alias, signup_consumer("20대", "여"))
        for _ in range(int(times)):
            if event_type == "virtual_purchase":
                world.purchase(consumer)
            else:
                world.view(consumer)


def kst_at(day, hour):
    return datetime.fromisoformat(day).replace(hour=hour, tzinfo=KST)


def funnel_events_stored(world, rows):
    """조회한 날(쉼표로 여러 개)은 KST 10:00에 조회, 구매한 날은 KST 12:00에 구매. 같은 날이어도 구매가 조회보다 뒤다."""
    for alias, viewed_days, bought_day in rows:
        consumer = world.consumers.setdefault(alias, signup_consumer("20대", "여"))
        for day in viewed_days.split(","):
            world.view(consumer, occurred_at=kst_at(day.strip(), 10))
        if bought_day:
            world.purchase_at(consumer, kst_at(bought_day.strip(), 12))


@given(parsers.re(r"상품 (?P<product>\S+)의 고유 조회자가 (?P<count>\d+)명이고"))
def unique_viewers(world, count):
    world.new_viewers(int(count))


@given(parsers.parse("상품 {product}의 조회 이벤트 {count:d}건이 {occurred_at}에 발생했고"))
def views_occurred_at(world, count, occurred_at):
    moment = datetime.fromisoformat(occurred_at.replace("Z", "+00:00"))
    for _ in range(count):  # 소비자는 조회마다 새로 가입시킨다
        world.view(signup_consumer("20대", "여"), occurred_at=moment)
    world.timed_views += count


@given(parsers.parse("그중 {count:d}명이 가상 구매를 했고"))
def some_viewers_purchased(world, count):
    assert len(world.viewers) >= count, "앞 문장이 만든 고유 조회자가 모자란다"
    buyers = world.viewers[:count]
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda consumer: place_order(consumer["accessToken"], world.product["id"], 1), buyers))
    world.purchase_events += count
    world.buyers.extend(buyers)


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


@given(parsers.parse("오늘이 {day}이고"))
def today_is(day):
    # 앞 문장들의 날짜 계산은 오늘이 그 날짜 이후여야 맞다. backend 시계는 바꿀 수 없다.
    if datetime.now(KST).date() < datetime.fromisoformat(day).date():
        pytest.skip(f"backend 시계를 바꿀 수 없어 실제 오늘이 {day} 이후일 때만 실행한다")


@given("상품 A에 조회·가상 구매 이벤트가 없고")
def no_events():
    pass


@given("상품 A의 고유 조회자 중 10대 남성과 50대+ 여성이 한 명도 없고")
def viewers_except_two_cells(world):
    # 조회자가 한 명도 없으면 고객군이 통째로 비므로, 나머지 8칸에 1명씩 둔다.
    for age_group in AGE_GROUPS:
        for gender in GENDERS:
            if (age_group, gender) not in (("10대", "남"), ("50대+", "여")):
                world.new_viewers(1, age_group, gender)


@given(parsers.re(r"상품 A의 (?P<target>.+)의 고유 조회자가 (?P<count>\d+)명이고"))
def target_viewers(world, target, count):
    count = int(count)
    if target == "상품 전체":
        world.new_viewers(count)
    elif target.endswith(" 주"):  # 주 시작일이 날짜. 그 주 안(화요일 10:00 KST)에 조회하게 한다
        world.new_viewers(count, occurred_at=kst_at(target[:-2], 10) + timedelta(days=1))
    else:  # "30대·여 고객군"
        age_group, gender = target.removesuffix(" 고객군").split("·")
        world.new_viewers(count, age_group, gender)


@given(parsers.re(r"소비자 (?P<alias>\w+)이 (?P<moment>\S+)에 상품 A를 처음 조회했고"))
def consumer_first_viewed(world, alias, moment):
    consumer = world.consumers.setdefault(alias, signup_consumer("20대", "여"))
    world.view(consumer, occurred_at=datetime.fromisoformat(moment))


@given(parsers.re(r"(?P<alias>\w+)이 (?P<moment>\S+)에 상품 A를 가상 구매했고"))
def consumer_purchased_at(world, alias, moment):
    world.purchase_at(world.consumers[alias], datetime.fromisoformat(moment))


# ---- When ----

@when(parsers.parse("기업 {company}가 상품 {product}의 대시보드를 조회하면"))
def read_dashboard(world):
    world.response = api("GET", f"/company/products/{world.product['id']}/metrics", token=world.company_token)


@when(parsers.parse("기업 {company}가 상품 {product}의 일별·주별 추이를 조회하면"))
def read_daily_and_weekly_trend(world):
    for unit in ("day", "week"):
        response = api("GET", f"/company/products/{world.product['id']}/metrics", token=world.company_token,
                       params={"unit": unit})
        assert response.status_code == 200, response.text
        world.trends[unit] = response.json()["trend"]


@when(parsers.re(r"기업 (?P<company>\w+)가 (?P<start>\d{4}-\d{2}-\d{2})부터 (?P<end>\d{4}-\d{2}-\d{2})까지의 주별 추이를 조회하면"))
def read_weekly_trend_between(world, start, end):
    world.response = api("GET", f"/company/products/{world.product['id']}/metrics", token=world.company_token,
                         params={"unit": "week", "from": start, "to": end})


@when(parsers.parse("기업 {company}가 상품 {product}의 주별 추이를 조회하면"))
def read_weekly_trend(world):
    world.response = api("GET", f"/company/products/{world.product['id']}/metrics", token=world.company_token,
                         params={"unit": "week"})


# ---- Then ----

@then(parsers.parse("조회 수는 {views:d}이고 고유 조회자 수는 {unique:d}이다"))
def view_counts(world, views, unique):
    assert (world.core("views"), world.core("uniqueViewers")) == (views, unique)


@then(parsers.parse("그 조회는 {day} 일별 값과 {week_start} 주별 값에 포함된다"))
def views_fall_in_day_and_week(world, day, week_start):
    assert world.timed_views > 0
    for unit, period in (("day", day), ("week", week_start)):
        cells = [cell for cell in world.trends[unit] if cell["period"] == period]
        assert cells, f"{unit} 추이에 {period} 칸이 없다: {world.trends[unit]}"
        assert cells[0]["views"] == world.timed_views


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


@then("조회 수·가상 구매 수·고유 조회자 수·고유 가상 구매자 수는 모두 0이다")
def all_counts_zero(world):
    core = world.metrics()["core"]
    assert (core["views"], core["purchases"], core["uniqueViewers"], core["uniqueBuyers"]) == (0, 0, 0, 0)


@then("가상 구매 전환율은 null이다")
def conversion_rate_null(world):
    assert world.metrics()["conversionRate"] is None


@then("일별·주별 추이와 고객군 목록은 비어 있다")
def trend_and_segments_empty(world):
    for unit in ("day", "week"):
        body = world.trend(unit)
        assert body["trend"] == []
        assert body["segments"] == {"ageGroup": [], "gender": [], "ageGroupGender": []}


@then(parsers.re(r"가상 구매 전환율은 (?P<rate>[0-9.]+)이다"))
def conversion_rate_is(world, rate):
    assert Decimal(str(world.metrics()["conversionRate"])) == Decimal(rate)


@then("연령대 고객군은 10대·20대·30대·40대·50대+ 순서로 5개다")
def age_group_segments(world):
    assert [cell["group"] for cell in world.metrics()["segments"]["ageGroup"]] == AGE_GROUPS


@then("성별 고객군은 여·남 순서로 2개다")
def gender_segments(world):
    assert [cell["group"] for cell in world.metrics()["segments"]["gender"]] == GENDERS


@then("연령대×성별 고객군은 10개다")
def cross_segments(world):
    cells = [cell["group"] for cell in world.metrics()["segments"]["ageGroupGender"]]
    assert cells == [f"{age}·{gender}" for age in AGE_GROUPS for gender in GENDERS]


@then("10대·남과 50대+·여 고객군의 고유 조회자는 0이고 전환율은 null이고 소표본이다")
def empty_cells(world):
    cells = {cell["group"]: cell for cell in world.metrics()["segments"]["ageGroupGender"]}
    for name in ("10대·남", "50대+·여"):
        cell = cells[name]
        assert (cell["uniqueViewers"], cell["rate"], cell["smallSample"]) == (0, None, True)


@then(parsers.re(r"그 (?P<target>.+)의 소표본 여부는 (?P<answer>예|아니오)이다"))
def small_sample_is(world, target, answer):
    if target == "상품 전체":
        flag = world.metrics()["core"]["smallSample"]
    elif target.endswith(" 주"):
        cells = [cell for cell in world.trend("week")["trend"] if cell["period"] == target[:-2]]
        assert cells, f"주별 추이에 {target} 칸이 없다"
        flag = cells[0]["smallSample"]
    else:
        name = target.removesuffix(" 고객군")
        cells = [cell for cell in world.metrics()["segments"]["ageGroupGender"] if cell["group"] == name]
        assert cells, f"{name} 고객군이 없다"
        flag = cells[0]["smallSample"]
    assert flag is (answer == "예")


@then("주별 추이는 다음과 같다")
def weekly_trend_table(world, datatable):
    cells = world.metrics()["trend"]
    rows = datatable[1:]  # 주 시작일, 고유 조회자, 전환한 조회자, 전환율, 가상 구매 수
    assert len(cells) == len(rows), cells
    for cell, (period, viewers, converted, rate, purchases) in zip(cells, rows):
        assert cell["period"] == period
        assert (cell["uniqueViewers"], cell["uniqueBuyers"], cell["purchases"]) == (int(viewers), int(converted), int(purchases))
        assert Decimal(str(cell["conversionRate"])) == Decimal(rate)


@then(parsers.re(r"기간 전체의 고유 조회자는 (?P<viewers>\d+)명, 고유 가상 구매자는 (?P<buyers>\d+)명, 전환율은 (?P<rate>[0-9.]+)이다"))
def whole_period(world, viewers, buyers, rate):
    body = world.metrics()
    assert (body["core"]["uniqueViewers"], body["core"]["uniqueBuyers"]) == (int(viewers), int(buyers))
    assert Decimal(str(body["conversionRate"])) == Decimal(rate)


@then(parsers.re(r"(?P<week>\d{4}-\d{2}-\d{2}) 주의 전환한 조회자는 (?P<count>\d+)명이다"))
def converted_viewers_in_week(world, week, count):
    cells = [cell for cell in world.metrics()["trend"] if cell["period"] == week]
    assert cells, f"주별 추이에 {week} 칸이 없다: {world.metrics()['trend']}"
    assert cells[0]["uniqueBuyers"] == int(count)
