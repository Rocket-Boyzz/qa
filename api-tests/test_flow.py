"""test-cases/flow.feature의 @API 시나리오 중 TC-FLOW-001 ①(직접 입력 등록 → 승인 → 진열 → 조회·구매 → 대시보드)을 실행한다(ROC-67).

.feature 원본을 복사하지 않고 그대로 읽는다(ADR-024). 전부 API로 한다(DB 쓰기 없음): 기업 가입, 등록 건·수정본(직접 입력 경로), 진열 요청,
운영자 승인, 장보기 목록 확인, 조회 이벤트(POST /events), 가상 주문(POST /virtual-orders), metrics 조회.
② AI 리포트와 ③ 아이디어 분석 경로는 backend API는 있지만 테스트 환경에 LLM 키·mock 스위치가 없어 결과가 나오지 않으므로 conftest의 QA_PENDING으로
건너뛴다(step은 ai에 LLM mock이 생기면 만든다).
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from pytest_bdd import given, parsers, scenarios, then, when

from support import (
    api, approve_review, create_draft, new_event, place_order, post_events, signup_company, signup_consumer,
    submit_draft,
)

scenarios("../test-cases/flow.feature")

KST = timezone(timedelta(hours=9))


def _kst_today():
    return datetime.now(KST).date()


@given("기업 K 계정과 운영자 계정이 있다", target_fixture="flow")
def accounts():
    # 운영자는 시드 계정(qa_operator)이라 승인할 때 로그인한다.
    return {"company_token": signup_company()["accessToken"]}


@given("기업 K가 '상품 페이지 바로 만들기'로 테스트 상품 T1을 만들어 진열 요청했고")
def t1_submitted(flow):
    flow["draft"] = create_draft(flow["company_token"])  # 바로 만들기 = entryPath direct
    flow["review_id"] = submit_draft(flow["company_token"], flow["draft"]["id"])


@given(parsers.parse("운영자가 {product}을 승인했고"))
def approved(flow, product):
    flow["product"] = {**flow["draft"], "id": approve_review(flow["review_id"])}
    flow["approved_on"] = _kst_today()


@given(parsers.parse("소비자 {viewers:d}명이 장보기에서 {product} 상세를 봤고 그중 {buyers:d}명이 {product2}을 바로 구매했고"))
def consumers_view_and_buy(flow, viewers, buyers, product, product2):
    target = flow["product"]

    def one(index):
        consumer = signup_consumer("20대", "여")
        token = consumer["accessToken"]
        if index == 0:
            assert _listed_in_shopping(token, target["id"]), "승인한 상품이 장보기 목록에 없다"
        event = new_event("product_view", target["id"], target["price"])
        assert post_events(token, [event]).status_code == 202
        if index < buyers:
            assert place_order(token, target["id"], 1).status_code == 201

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(one, range(viewers)))


def _listed_in_shopping(token, product_id):
    """GET /products를 끝까지 넘기며 상품이 있는지 본다."""
    cursor = None
    while True:
        params = {"size": 100, **({"cursor": cursor} if cursor else {})}
        body = api("GET", "/products", token=token, params=params).json()
        if any(item["id"] == product_id for item in body["items"]):
            return True
        cursor = body.get("nextCursor")
        if not cursor:
            return False


@when(parsers.parse("기업 K가 {product}의 대시보드를 조회하면"))
def read_dashboard(flow):
    response = api("GET", f"/company/products/{flow['product']['id']}/metrics", token=flow["company_token"])
    assert response.status_code == 200, response.text
    flow["metrics"] = response.json()


@then(parsers.parse("고유 조회자는 {viewers:d}명, 고유 가상 구매자는 {buyers:d}명, 가상 구매 전환율은 {percent:d}%다"))
def core_numbers(flow, viewers, buyers, percent):
    metrics = flow["metrics"]
    assert (metrics["core"]["uniqueViewers"], metrics["core"]["uniqueBuyers"]) == (viewers, buyers)
    assert Decimal(str(metrics["conversionRate"])) * 100 == percent  # 응답은 0~1 비율


@then(parsers.parse("{product}은 진열 중이고 수집 시작일은 승인한 날이다"))
def listed_since_approval(flow):
    # 진열 중: 목록에 보이고(위 단계) 지표가 계산된다. 수집 시작일은 listedAt(UTC)을 KST 날짜로 바꿔 승인한 날과 비교한다.
    listed_at = datetime.fromisoformat(flow["metrics"]["collection"]["listedAt"].replace("Z", "+00:00"))
    assert listed_at.astimezone(KST).date() == flow["approved_on"]
