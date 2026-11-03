"""test-cases/auth.feature의 @API 시나리오 중 TC-AUTH-007(AC-10, 기업 간 대시보드 접근)을 실행한다(ROC-74).

.feature 원본을 복사하지 않고 그대로 읽는다(ADR-024). 기업 A·B 가입, 상품 등록 → 운영자 승인 진열, 대시보드(metrics) 요청까지 전부 API로 하고 DB는 쓰지 않는다.
TC-AUTH-009(AI 인사이트)는 backend 복사본에서 @todo라 conftest가 건너뛴다. 풀리면 이 파일에 step을 더한다.
"""
from pytest_bdd import given, parsers, scenarios, then, when

from support import api, list_new_product, signup_company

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
