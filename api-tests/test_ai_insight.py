"""test-cases/ai-insight.feature의 @API 시나리오 중 qa Test env에서 재현할 수 있는 것(TC-AI-001 접수, TC-AI-015 NO_DATA·소표본)을 실행한다(ROC-100).

.feature 원본을 복사하지 않고 그대로 읽는다(ADR-024). 모두 @BE @API라 backend 복사본에 없거나 @todo이면 conftest가 건너뛴다.
인사이트 접수는 POST /company/products/{id}/insights, 작업 조회는 GET /ai-jobs/{jobId}다. "AI 서버에 요청이 가지 않는다"·"AI 서버 호출은 N번이다"는
ai 컨테이너 접근 로그의 POST /ai/v1/insights 줄 수 차이로 본다(test_auth.py TC-AUTH-009와 같다).

배경의 상품 A(고유 조회자 100명, 구매자 15명)는 그 상품을 쓰는 시나리오에서 처음 쓸 때 API로 만든다.
상품 B의 "2026-11-01~2026-11-05에 고유 조회자가 N명": 진열일은 승인한 날이라 데이터 준비에 한해 DB로 product.listedAt을 기간 전날로 앞당기고
(test_dashboard.py와 같은 예외), 조회 이벤트는 POST /events에 과거 occurredAt으로 넣는다.

LLM mock으로 재현할 수 없는 시나리오(TC-AI-003·014 검증 실패, TC-AI-016 작업 실패)는 conftest QA_PENDING이 이유와 함께 건너뛴다.
"""
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time as clock, timedelta, timezone

from pytest_bdd import given, parsers, scenarios, then, when

from support import (
    ai_insight_requests, api, list_new_product, new_event, place_order, post_events, signup_company, signup_consumer,
)

scenarios("../test-cases/ai-insight.feature")

KST = timezone(timedelta(hours=9))


@given("상품 A의 집계 결과가 다음과 같고", target_fixture="world")
def product_a_metrics(datatable):
    return {"company_token": signup_company()["accessToken"], "metrics_a": {name: int(value) for name, value in datatable[1:]}}


def product_a(world):
    """배경 표대로 기업 K의 상품 A를 진열하고 고유 조회자 N명이 상세를 보게 한 뒤 그중 M명이 가상 구매한다. 처음 쓸 때 한 번만 만든다."""
    if "product_a" not in world:
        product = list_new_product(world["company_token"])
        buyers = world["metrics_a"]["고유 가상 구매자 수"]

        def one(index):
            token = signup_consumer()["accessToken"]
            assert post_events(token, [new_event("product_view", product["id"], product["price"])]).status_code == 202
            if index < buyers:
                assert place_order(token, product["id"], 1).status_code == 201

        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(one, range(world["metrics_a"]["고유 조회자 수"])))
        world["product_a"] = product
    return world["product_a"]


def request_insight(world, product, period=None):
    world["ai_requests_before"] = ai_insight_requests()
    world["response"] = api("POST", f"/company/products/{product['id']}/insights", token=world["company_token"],
                            json=period or {})  # 기간 생략 = 운영 기간
    return world["response"]


# ── TC-AI-001 접수·작업 조회 ──

@when("기업 K가 상품 A의 AI 인사이트를 요청하면")
def request_a(world):
    request_insight(world, product_a(world))


@given("기업 K가 상품 A의 AI 인사이트를 요청해 작업 J1이 만들어졌고")
def job_created(world):
    response = request_insight(world, product_a(world))
    assert response.status_code == 202, response.text
    world["job_id"] = response.json()["jobId"]


@when("기업 K가 작업 J1을 조회하면")
def read_job(world):
    world["response"] = api("GET", f"/ai-jobs/{world['job_id']}", token=world["company_token"])


@then(parsers.parse("응답 상태 코드는 {status:d}이다"))
def response_status(world, status):
    assert world["response"].status_code == status, world["response"].text


@then("응답에 작업 ID가 있고 작업 상태는 CREATED다")
def accepted_created(world):
    body = world["response"].json()
    assert body["jobId"] and body["status"] == "CREATED", body


@then('응답의 작업 조회 경로는 "/api/v1/ai-jobs/{작업 ID}"다')
def status_url(world):
    body = world["response"].json()
    assert body["statusUrl"] == f"/api/v1/ai-jobs/{body['jobId']}", body


@then("응답에 실행 ID가 있다")
def has_trace_id(world):
    assert world["response"].json().get("traceId"), world["response"].text


# ── TC-AI-015 NO_DATA·소표본 ──

@given(
    parsers.re(r"기업 K의 상품 B는 (?P<start>[\d-]+)~(?P<end>[\d-]+)에 고유 조회자가 (?P<viewers>\d+)명이고"),
    converters={"start": date.fromisoformat, "viewers": int},
)
def product_b(world, db, start, end, viewers):
    product = list_new_product(world["company_token"])
    listed_at = datetime.combine(start - timedelta(days=1), clock(10), KST)
    db.execute('update product set "listedAt" = %s where id = %s', (listed_at, product["id"]))
    viewed_at = datetime.combine(start, clock(12), KST)
    for _ in range(viewers):
        token = signup_consumer()["accessToken"]
        assert post_events(token, [new_event("product_view", product["id"], product["price"], viewed_at)]).status_code == 202
    world["product_b"] = product


@when(parsers.re(r"기업 K가 상품 B의 (?P<start>[\d-]+)~(?P<end>[\d-]+) 인사이트를 요청하면"))
def request_b(world, start, end):
    request_insight(world, world["product_b"], {"from": start, "to": end})


@then(parsers.parse("오류 코드는 {code}다"))
def error_code(world, code):
    assert world["response"].json()["error"]["code"] == code, world["response"].text


@then("AI 서버에 인사이트 요청이 가지 않는다")
def no_insight_request_to_ai(world):
    assert ai_insight_requests() == world["ai_requests_before"]


@then(parsers.parse("AI 서버 호출은 {count:d}번이다"))
def insight_requests_to_ai(world, count):
    # 접근 로그가 docker logs에 늦게 보일 수 있어 잠깐 기다린다.
    deadline = time.monotonic() + 3
    while (calls := ai_insight_requests() - world["ai_requests_before"]) < count and time.monotonic() < deadline:
        time.sleep(0.2)
    assert calls == count
