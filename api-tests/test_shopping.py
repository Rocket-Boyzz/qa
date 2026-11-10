"""test-cases/shopping.feature의 @API 시나리오(TC-SHOP-012, NFR-006)를 실행한다(ROC-74).

.feature 원본을 복사하지 않고 그대로 읽는다(ADR-024). 소비자 가입과 가상 주문은 실제 API로 한다.
타인 주문 거부는 API 명세서 §8대로 403 FORBIDDEN_ORDER를 기대한다(backend ShoppingSteps와 같다).
"""
from pytest_bdd import given, parsers, scenarios, then, when

from support import SEED_LEAF_CATEGORY_ID, api, place_order, signup_consumer

scenarios("../test-cases/shopping.feature")

SEED_PRODUCTS = {"A": "QA 샘플 상품 A"}  # test-data/seed.sql
ORDER_FIELDS = {"items", "productId", "productName", "presentedPrice", "quantity", "orderNo"}


def _keys(value) -> set[str]:
    """응답 JSON 어디에든 들어 있는 키 이름."""
    if isinstance(value, dict):
        return set(value).union(*map(_keys, value.values()))
    if isinstance(value, list):
        return set().union(*map(_keys, value))
    return set()


class World:
    """문장에 나온 소비자(C1·C2)와 주문(O1·O2). 같은 이름은 같은 계정·주문을 가리킨다."""

    def __init__(self):
        self.consumers: dict[str, dict] = {}
        self.orders: dict[str, dict] = {}

    def consumer(self, name: str) -> dict:
        if name not in self.consumers:
            self.consumers[name] = signup_consumer("20대", "여")
        return self.consumers[name]

    def order(self, consumer: str, order: str, product_id: str):
        response = place_order(self.consumer(consumer)["accessToken"], product_id, 1)
        assert response.status_code == 201, response.text
        self.orders[order] = response.json()


@given(parsers.parse("진열 중인 상품 {name}의 가격은 {price}원이다"), target_fixture="product")
def listed_product(consumer, name, price):
    params = {"size": 100, "categoryId": SEED_LEAF_CATEGORY_ID}  # dev는 진열 상품이 많아 시드 세부 카테고리로 좁힌다
    items = api("GET", "/products", token=consumer["accessToken"], params=params).json()["items"]
    found = [item for item in items if item["name"] == SEED_PRODUCTS[name]]
    assert found, f"{SEED_PRODUCTS[name]}이 진열 목록에 없다. test-data/seed.sql을 넣었는지 확인한다."
    assert found[0]["price"] == int(price.replace(",", ""))
    return found[0]


@given("소비자 C2의 가상 주문 O2가 있고", target_fixture="world")
def c2_order(product):
    world = World()
    world.order("C2", "O2", product["id"])
    return world


@given("소비자 C1의 가상 주문 O1과 소비자 C2의 가상 주문 O2가 있고", target_fixture="world")
def c1_and_c2_orders(product):
    world = World()
    world.order("C1", "O1", product["id"])
    world.order("C2", "O2", product["id"])
    return world


@given("소비자 C1이 로그인해 있고")
def c1_logged_in(world):
    world.consumer("C1")


@when("C1이 주문 O2의 상세를 요청하면", target_fixture="response")
def c1_requests_o2(world):
    return api("GET", f"/virtual-orders/{world.orders['O2']['id']}", token=world.consumer("C1")["accessToken"])


@when("C1이 주문 목록을 조회하면", target_fixture="response")
def c1_lists_orders(world):
    return api("GET", "/virtual-orders", token=world.consumer("C1")["accessToken"], params={"size": 100})


@then("요청은 거부된다")
def rejected(response):
    assert response.status_code == 403, response.text
    assert response.json()["error"]["code"] == "FORBIDDEN_ORDER"


@then("응답에 주문 O2의 상품·가격·수량이 없다")
def no_order_data(response):
    assert not _keys(response.json()) & ORDER_FIELDS, response.text


@then("목록에는 O1만 있다")
def only_o1(world, response):
    assert response.status_code == 200, response.text
    assert [item["id"] for item in response.json()["items"]] == [world.orders["O1"]["id"]]
