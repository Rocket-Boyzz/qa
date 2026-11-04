"""test-cases/product-register.feature의 @API 시나리오(TC-REG-007, AC-07)를 실행한다(ROC-74).

승인 전 상품의 상세 주소 404와 행동 이벤트 거부를 확인한다.

.feature 원본을 복사하지 않고 그대로 읽는다(ADR-024). 기업 가입, 등록 건·수정본 저장, 진열 요청, 운영자 승인은 실제 API로 한다.
이벤트가 저장되지 않았는지는 backend에 조회 API가 없어 DB(behaviorEvent)를 직접 읽어 확인한다.
"""
from pytest_bdd import given, parsers, scenarios, then, when

from support import api, approve_review, create_draft, new_event, post_events, signup_consumer, signup_company, submit_draft

scenarios("../test-cases/product-register.feature")


# ---- Given ----

@given("기업 K 계정으로 로그인해 있고", target_fixture="company_k")
def company_k():
    return signup_company()["accessToken"]


@given("기업 K의 테스트 상품 등록 건 D1이 있다", target_fixture="d1")
def d1_exists(company_k):
    return create_draft(company_k)


@given(parsers.parse("D1의 상태가 {status}이고"))
def d1_status(company_k, d1, status):
    # 이 파일에서 쓰는 상태만 만든다. 반려는 해당 시나리오(@BE·@FE·@E2E)가 다른 계층에서 실행한다.
    assert status in ("draft", "pending", "approved"), f"지원하지 않는 등록 상태: {status}"
    if status == "draft":
        return  # 수정본만 저장한 상태
    review_id = submit_draft(company_k, d1["id"])
    if status == "approved":
        approve_review(review_id)


# ---- When ----

@when("소비자가 D1 상품의 상세 조회 이벤트를 보내면", target_fixture="sent")
def consumer_views_d1(d1):
    # 승인 전에는 product 행이 없어 상품 ID를 알 수 없다. D1을 가리킬 수 있는 등록 건 ID를 productId로 보낸다(backend EventSteps와 같다).
    consumer = signup_consumer("20대", "여")
    event = new_event("product_view", d1["id"], d1["price"])
    return {"event": event, "response": post_events(consumer["accessToken"], [event])}


@when("소비자가 D1 상품의 상세 주소로 직접 들어가면", target_fixture="detail")
def consumer_opens_d1_detail(d1):
    # 승인 전에는 진열 상품 ID가 없어 등록 건 ID로 상세 주소를 만든다(backend ShoppingSteps와 같다).
    consumer = signup_consumer("20대", "여")
    return api("GET", f"/products/{d1['id']}", token=consumer["accessToken"])


# ---- Then ----

@then(parsers.parse("응답 상태 코드는 {code:d}다"))
def detail_status(detail, code):
    assert detail.status_code == code, detail.text


@then(parsers.parse("D1 상품으로 저장된 이벤트는 {count:d}건이다"))
def stored_events_of_d1(db, sent, count):
    # 다른 이유(인증 실패 등)로 거부돼도 0건이 되므로 INVALID_EVENT로 거부됐는지 함께 확인한다.
    response = sent["response"]
    assert response.status_code == 400, response.text
    assert response.json()["error"]["code"] == "INVALID_EVENT"
    stored = db.execute('select count(*) from "behaviorEvent" where id = %s', (sent["event"]["id"],)).fetchone()[0]
    assert stored == count
