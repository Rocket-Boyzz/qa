"""띄운 테스트 환경이 살아 있고 테스트 데이터가 들어갔는지 확인한다(ROC-72, docs/test-env.md)."""
import uuid

import requests

from support import (
    AI_URL, BACKEND_URL, NAME_PREFIX, OPERATOR_LOGIN_ID, OPERATOR_PASSWORD, SEED_LEAF_CATEGORY_ID, api, fake_biz_reg_no,
    skip_on_dev,
)

SEED_PRODUCT_A = "QA 샘플 상품 A"
SEED_PRODUCT_A_PRICE = 3000
SEED_PRODUCT_B = "QA 샘플 상품 B"


def test_backend_health_is_up():
    response = requests.get(f"{BACKEND_URL}/actuator/health", timeout=10)
    assert response.status_code == 200
    assert response.json()["status"] == "UP"


def test_ai_health_is_ok():
    skip_on_dev("AI 서버 헬스체크(dev AI 서버는 외부에 열려 있지 않음. backend가 배포 때 확인한다)")
    response = requests.get(f"{AI_URL}/health", timeout=10)
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_consumer_sees_seeded_products(consumer):
    # 시드 세부 카테고리로 좁혀 찾는다. dev는 진열 상품이 많아 첫 페이지에 시드 상품이 없을 수 있다.
    response = api("GET", "/products", token=consumer["accessToken"], params={"size": 100, "categoryId": SEED_LEAF_CATEGORY_ID})
    assert response.status_code == 200
    prices = {item["name"]: item["price"] for item in response.json()["items"]}
    assert prices[SEED_PRODUCT_A] == SEED_PRODUCT_A_PRICE
    assert SEED_PRODUCT_B in prices


def test_products_require_login():
    assert api("GET", "/products").status_code == 401


def test_company_can_sign_up():
    password = uuid.uuid4().hex
    body = {
        "name": f"{NAME_PREFIX} 테스트 기업",
        "bizRegNo": fake_biz_reg_no(),
        "loginId": f"qa_{uuid.uuid4().hex[:8]}",
        "password": password,
        "passwordConfirm": password,
    }
    response = api("POST", "/companies", json=body)
    assert response.status_code == 201
    assert response.json()["accessToken"]


def test_seeded_operator_can_log_in():
    body = {"loginId": OPERATOR_LOGIN_ID, "password": OPERATOR_PASSWORD}
    response = api("POST", "/operators/login", json=body)
    assert response.status_code == 200
    assert response.json()["accessToken"]
