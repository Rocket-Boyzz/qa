"""띄운 테스트 환경이 살아 있고 테스트 데이터가 들어갔는지 확인한다(ROC-72, docs/test-env.md)."""
import os
import random
import uuid

import requests

from support import AI_URL, BACKEND_URL, api

SEED_PRODUCT_A = "QA 샘플 상품 A"
SEED_PRODUCT_A_PRICE = 3000
SEED_PRODUCT_B = "QA 샘플 상품 B"


def test_backend_health_is_up():
    response = requests.get(f"{BACKEND_URL}/actuator/health", timeout=10)
    assert response.status_code == 200
    assert response.json()["status"] == "UP"


def test_ai_health_is_ok():
    response = requests.get(f"{AI_URL}/health", timeout=10)
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_consumer_sees_seeded_products(consumer):
    response = api("GET", "/products", token=consumer["accessToken"], params={"size": 100})
    assert response.status_code == 200
    prices = {item["name"]: item["price"] for item in response.json()["items"]}
    assert prices[SEED_PRODUCT_A] == SEED_PRODUCT_A_PRICE
    assert SEED_PRODUCT_B in prices


def test_products_require_login():
    assert api("GET", "/products").status_code == 401


def test_company_can_sign_up():
    password = uuid.uuid4().hex
    body = {
        "name": "QA 테스트 기업",
        "bizRegNo": f"{random.randrange(10**10):010d}",  # 실제 사업자번호가 아니다
        "loginId": f"qa_{uuid.uuid4().hex[:8]}",
        "password": password,
        "passwordConfirm": password,
    }
    response = api("POST", "/companies", json=body)
    assert response.status_code == 201
    assert response.json()["accessToken"]


def test_seeded_operator_can_log_in():
    body = {"loginId": "qa_operator", "password": os.environ["OPERATOR_PASSWORD"]}
    response = api("POST", "/operators/login", json=body)
    assert response.status_code == 200
    assert response.json()["accessToken"]
