"""test-cases/auth.feature의 @API 시나리오 중 TC-AUTH-007(대시보드)·TC-AUTH-009(AI 인사이트) 기업 간 접근(AC-10)을 실행한다(ROC-74, ROC-127).

.feature 원본을 복사하지 않고 그대로 읽는다(ADR-024). 기업 A·B 가입, 상품 등록 → 운영자 승인 진열, 요청까지 전부 API로 하고 DB는 쓰지 않는다.
TC-AUTH-009: 인사이트 접수는 POST /company/products/{id}/insights, 작업 조회는 GET /ai-jobs/{jobId}다. backend는 compose의 AI_BASE_URL로
진짜 ai 컨테이너를 부른다. "AI 서버에 요청이 가지 않는다"는 ai 컨테이너 접근 로그(uvicorn)의 POST /ai/v1/insights 줄 수가 늘지 않았는지로 본다.
"""
import os
import subprocess

from pytest_bdd import given, parsers, scenarios, then, when

from support import api, list_new_product, new_event, post_events, signup_company, signup_consumer

scenarios("../test-cases/auth.feature")

METRICS_KEYS = ("core", "conversionRate", "trend", "collection")  # 상품 지표 응답의 최상위 키


@given(parsers.parse("기업 A와 기업 B가 있고 상품 {product}은 기업 {owner}의 상품이다"), target_fixture="world")
def companies_and_product(product, owner):
    tokens = {name: signup_company()["accessToken"] for name in ("A", "B")}
    return {"tokens": tokens, "product": list_new_product(tokens[owner])}


@given(parsers.parse("기업 {name} 계정으로 로그인해 있고"))
def logged_in(world, name):
    world["token"] = world["tokens"][name]  # 가입 응답의 accessToken이 로그인 상태다


@when(parsers.parse("상품 {product}의 대시보드를 요청하면"))
def request_dashboard(world):
    world["response"] = api("GET", f"/company/products/{world['product']['id']}/metrics", token=world["token"])


@then(parsers.parse("응답 상태 코드는 {status:d}이다"))
def response_status(world, status):
    assert world["response"].status_code == status, world["response"].text


@then(parsers.parse("오류 코드는 {code}다"))
def error_code(world, code):
    assert world["response"].json()["error"]["code"] == code


@then(parsers.parse("응답에 상품 {product}의 지표가 없다"))
def no_metrics_in_response(world):
    response = world["response"]
    body = response.json()
    assert not [key for key in METRICS_KEYS if key in body]
    assert world["product"]["id"] not in response.text  # 다른 기업 상품의 ID도 돌려주지 않는다


AI_CONTAINER = os.environ.get("AI_CONTAINER", "naeil-qa-ai-1")  # docker-compose.test.yml의 name: naeil-qa
AI_INSIGHT_LOG = '"POST /ai/v1/insights '  # uvicorn 접근 로그 한 줄의 요청 부분


def ai_insight_requests() -> int:
    """ai 컨테이너가 지금까지 받은 인사이트 접수 요청 수. uvicorn 접근 로그는 stderr로 나온다."""
    logs = subprocess.run(["docker", "logs", AI_CONTAINER], capture_output=True, text=True, check=True)
    return (logs.stdout + logs.stderr).count(AI_INSIGHT_LOG)


def request_insight(token: str, product_id: str):
    return api("POST", f"/company/products/{product_id}/insights", token=token, json={})  # 기간 생략 = 운영 기간


@when(parsers.parse("상품 {product}의 AI 인사이트를 요청하면"))
def request_insight_step(world):
    world["ai_requests_before"] = ai_insight_requests()
    world["response"] = request_insight(world["token"], world["product"]["id"])


@then("AI 서버에 인사이트 요청이 가지 않는다")
def no_insight_request_to_ai(world):
    assert ai_insight_requests() == world["ai_requests_before"]


@given(parsers.parse("기업 {owner}가 상품 {product}의 AI 인사이트를 요청해 작업 {job}이 만들어졌고"), target_fixture="world")
def company_requested_insight(owner, product, job):
    world = companies_and_product(product, owner)
    target = world["product"]
    viewer = signup_consumer()  # 기간 안에 조회자가 없으면 422 NO_DATA라 한 명 조회시킨다
    assert post_events(viewer["accessToken"], [new_event("product_view", target["id"], target["price"])]).status_code == 202
    response = request_insight(world["tokens"][owner], target["id"])
    assert response.status_code == 202, response.text
    world["job_id"] = response.json()["jobId"]
    return world


@when(parsers.parse("작업 {job}의 상태를 조회하면"))
def request_job(world):
    world["response"] = api("GET", f"/ai-jobs/{world['job_id']}", token=world["token"])


def _keys(value) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {key for child in value.values() for key in _keys(child)}
    if isinstance(value, list):
        return {key for child in value for key in _keys(child)}
    return set()


@then(parsers.parse("응답에 작업 {job}의 결과가 없다"))
def no_job_result(world):
    response = world["response"]
    body = response.json()
    assert set(body) == {"error"}, response.text  # 공통 오류 형식뿐
    assert not _keys(body) & {"result", "status", "jobId", "traceId"}, response.text
    assert world["job_id"] not in response.text
