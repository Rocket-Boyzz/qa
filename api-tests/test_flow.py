"""test-cases/flow.feature의 @API 시나리오(TC-FLOW-001·002)를 실행한다(ROC-67).

.feature 원본을 복사하지 않고 그대로 읽는다(ADR-024). 전부 API로 한다(DB 쓰기 없음): 기업 가입, 등록 건·수정본, 진열 요청,
운영자 승인, 장보기 목록 확인, 조회 이벤트(POST /events), 가상 주문(POST /virtual-orders), metrics 조회.
AI 리포트(TC-FLOW-001 ②)와 아이디어 분석 경로(TC-FLOW-002)는 테스트 환경 ai의 LLM mock(LLM_MODE=mock, ai ROC-243)으로 끝난다.
mock 결과는 입력을 그대로 옮긴 고정 형식이라 문장 품질은 보지 않고, 단계 사이에 값이 이어지는지만 본다.
"""
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from pytest_bdd import given, parsers, scenarios, then, when

from support import (
    SEED_LEAF_CATEGORY_ID, api, approve_review, create_draft, new_event, place_order, post_events, signup_company,
    signup_consumer, submit_draft,
)

scenarios("../test-cases/flow.feature")

KST = timezone(timedelta(hours=9))
JOB_TIMEOUT_SECONDS = 60  # mock이라 몇 초면 끝난다. 1차 분석은 조회할 때 backend가 네이버 조회(키 없음 → failed)를 이어 한다.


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


@given(parsers.re(r"운영자가 (?P<product>\S+)[을를] 승인했고"))
def approved(flow, product):
    flow["product"] = {**flow["draft"], "id": approve_review(flow["review_id"])}
    flow["approved_on"] = _kst_today()


@given(
    parsers.re(r"소비자 (?P<viewers>\d+)명이 장보기에서 (?P<product>\S+) 상세를 봤고 그중 (?P<buyers>\d+)명이 \S+[을를] 바로 구매했고"),
    converters={"viewers": int, "buyers": int},
)
def consumers_view_and_buy(flow, viewers, buyers, product):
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


def wait_job(token, job_id):
    """GET /ai-jobs/{jobId}를 COMPLETED·FAILED가 될 때까지 부른다. 마지막 응답 본문을 돌려준다."""
    deadline = time.monotonic() + JOB_TIMEOUT_SECONDS
    while True:
        response = api("GET", f"/ai-jobs/{job_id}", token=token)
        assert response.status_code == 200, response.text
        body = response.json()
        if body["status"] in ("COMPLETED", "FAILED") or time.monotonic() > deadline:
            return body
        time.sleep(1)


# ── TC-FLOW-001 ② AI 리포트 ──

@when(parsers.parse("기업 K가 {product}의 AI 인사이트를 요청하면"))
def request_insight(flow):
    token = flow["company_token"]
    response = api("POST", f"/company/products/{flow['product']['id']}/insights", token=token, json={})
    assert response.status_code == 202, response.text
    flow["job"] = wait_job(token, response.json()["jobId"])


@then("인사이트 작업 상태는 COMPLETED다")
def insight_completed(flow):
    assert flow["job"]["status"] == "COMPLETED", flow["job"]


@then(parsers.parse("인사이트의 근거 지표에 가상 구매 전환율 {percent:d}%가 있다"))
def evidence_has_conversion(flow, percent):
    evidence = flow["job"]["result"]["insight"]["evidence"]
    values = [Decimal(str(item["value"])) for item in evidence if item["metric"].startswith("가상 구매 전환율")]
    assert values == [percent], evidence  # 대시보드(core_numbers)와 같은 값을 퍼센트로 인용한다


@then("인사이트 8개 항목이 모두 채워져 있다")
def insight_items_filled(flow):
    insight = flow["job"]["result"]["insight"]
    items = ("conclusion", "summary", "evidence", "target", "improve", "limit", "risk", "next")
    assert [item for item in items if not insight.get(item)] == [], insight


# ── TC-FLOW-002 아이디어 분석 경로 ──

@given("기업 K가 '아이디어 분석부터'로 한 줄 소개를 보내 1차 분석 결과를 받았고")
def idea_analysis(flow):
    token = flow["company_token"]
    response = api("POST", "/idea-analyses", token=token, json={"oneLiner": "매콤한 국물 떡볶이 밀키트"})
    assert response.status_code == 202, response.text
    job = wait_job(token, response.json()["jobId"])
    assert job["status"] == "COMPLETED", job
    flow["analysis"] = job["result"]


@given(parsers.parse("분석 결과의 카테고리와 설명 초안을 고쳐 테스트 상품 {product}로 진열 요청했고"))
def edit_and_submit(flow):
    token = flow["company_token"]
    analyzed_category = flow["analysis"]["category"]["id"]
    draft_input = {"name": "QA 떡볶이 밀키트", "categoryId": analyzed_category, "price": 2900, "unitLabel": "500g",
                   "keyFeatures": "국물이 넉넉한 떡볶이", "totalAmount": 500}
    response = api("POST", "/intro-drafts", token=token, json=draft_input)
    assert response.status_code == 202, response.text
    job = wait_job(token, response.json()["jobId"])
    assert job["status"] == "COMPLETED", job
    # 기업이 고친 값: 카테고리는 시드 세부 카테고리로 바꾸고(분석은 실제 카테고리 중에서 고르므로 다르다), 초안 뒤에 한 문장을 붙인다.
    assert analyzed_category != SEED_LEAF_CATEGORY_ID
    flow["edited"] = {"categoryId": SEED_LEAF_CATEGORY_ID,
                      "description": f"{job['result']['description']} 기업이 덧붙인 QA 문장."}
    flow["draft"] = create_draft(token, entry_path="analysis", **flow["edited"])
    flow["review_id"] = submit_draft(token, flow["draft"]["id"])


@then(parsers.parse("고유 조회자는 {viewers:d}명, 가상 구매 전환율은 {percent:d}%다"))
def viewers_and_conversion(flow, viewers, percent):
    metrics = flow["metrics"]
    assert metrics["core"]["uniqueViewers"] == viewers
    assert Decimal(str(metrics["conversionRate"])) * 100 == percent


@then(parsers.parse("{product} 상세의 카테고리와 설명은 기업이 고친 내용이다"))
def detail_shows_edits(flow):
    token = signup_consumer()["accessToken"]
    response = api("GET", f"/products/{flow['product']['id']}", token=token)
    assert response.status_code == 200, response.text
    detail = response.json()
    assert (detail["categoryId"], detail["description"]) == (flow["edited"]["categoryId"], flow["edited"]["description"])
