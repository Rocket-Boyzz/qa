"""test-cases/event.feature의 @API 시나리오(TC-EVT-001, TC-EVT-003)를 실행한다(ROC-65).

.feature 원본을 복사하지 않고 그대로 읽는다(ADR-024: 원본은 test-cases/, qa의 @API·@E2E는 이 레포에서 실행).
이 파일은 연결 코드만 둔다. 이벤트 저장 결과는 backend에 조회 API가 없어 DB(behaviorEvent)를 직접 읽어 확인한다.
"""
import uuid
from datetime import datetime, timedelta

from pytest_bdd import given, parsers, scenarios, then, when

from support import SEED_LEAF_CATEGORY_ID, api, iso_utc, new_event, now_utc, place_order, post_events, signup_consumer

scenarios("../test-cases/event.feature")

PRODUCT_A_NAME = "QA 샘플 상품 A"  # test-data/seed.sql
GENDERS = {"여성": "여", "남성": "남"}  # 문장의 성별 표현 → 저장값
ACTION_EVENT_TYPES = {"상세 조회": "product_view", "장바구니 담기": "cart_add"}  # 문장의 행동 → eventType


class Sent:
    """When 단계가 보낸 이벤트들과 받은 응답들(같은 순서)."""

    def __init__(self, events, responses):
        self.events = events
        self.responses = responses

    @property
    def last_event(self):
        return self.events[-1]

    @property
    def last_response(self):
        return self.responses[-1]


def _count(db, sql, *params):
    return db.execute(sql, params).fetchone()[0]


# ---- Given ----

@given(parsers.parse("{age_group} {gender} 소비자 C1이 로그인해 있고"), target_fixture="c1")
def c1(age_group, gender):
    return signup_consumer(age_group, GENDERS[gender])


@given(parsers.parse("진열 중인 상품 A의 제시 가격은 {price}원이다"), target_fixture="product_a")
def product_a(c1, price):
    expected = int(price.replace(",", ""))
    params = {"size": 100, "categoryId": SEED_LEAF_CATEGORY_ID}  # dev는 진열 상품이 많아 시드 세부 카테고리로 좁힌다
    items = api("GET", "/products", token=c1["accessToken"], params=params).json()["items"]
    found = [item for item in items if item["name"] == PRODUCT_A_NAME]
    assert found, f"{PRODUCT_A_NAME}이 진열 목록에 없다. test-data/seed.sql을 넣었는지 확인한다."
    assert found[0]["price"] == expected
    return {"id": found[0]["id"], "price": expected}


@given("C1이 이벤트 ID E1로 상품 A 상세 조회 이벤트를 보냈고", target_fixture="e1")
def e1_sent(c1, product_a):
    event = new_event("product_view", product_a["id"], product_a["price"])
    assert post_events(c1["accessToken"], [event]).status_code == 202
    return event


@given(parsers.parse("C1이 Idempotency-Key K1로 상품 A를 {quantity:d}개 바로 구매했고"), target_fixture="k1")
def ordered_with_key(c1, product_a, quantity):
    key = f"qa-k1-{uuid.uuid4()}"
    assert place_order(c1["accessToken"], product_a["id"], quantity, key).status_code == 201
    return {"key": key, "quantity": quantity}


# ---- When ----

@when(parsers.parse("C1이 상품 A에서 {action} 이벤트를 보내면"), target_fixture="sent")
def send_action(c1, product_a, action):
    event = new_event(ACTION_EVENT_TYPES[action], product_a["id"], product_a["price"])
    return Sent([event], [post_events(c1["accessToken"], [event])])


@when(parsers.parse("C1이 상품 A를 {quantity:d}개 바로 구매하면"), target_fixture="order")
def buy_now(c1, product_a, quantity):
    response = place_order(c1["accessToken"], product_a["id"], quantity)
    assert response.status_code == 201, response.text
    return response.json()


@when("C1이 상품 A 가상 구매 이벤트를 이벤트 수집 API로 보내면", target_fixture="sent")
def send_virtual_purchase(c1, product_a):
    event = new_event("virtual_purchase", product_a["id"], product_a["price"])
    return Sent([event], [post_events(c1["accessToken"], [event])])


@when(
    parsers.parse("C1이 연령대를 {age_group}, 성별을 {gender}으로 적어 상품 A 상세 조회 이벤트를 보내면"),
    target_fixture="sent",
)
def send_with_client_profile(c1, product_a, age_group, gender):
    event = new_event("product_view", product_a["id"], product_a["price"], ageGroup=age_group, gender=gender)
    return Sent([event], [post_events(c1["accessToken"], [event])])


@when(parsers.parse("C1이 이벤트 ID가 같은 상품 A 상세 조회 이벤트를 {times:d}번 보내면"), target_fixture="sent")
def send_same_id(c1, product_a, times):
    event = new_event("product_view", product_a["id"], product_a["price"])
    return Sent([event] * times, [post_events(c1["accessToken"], [event]) for _ in range(times)])


@when("C1이 같은 이벤트 ID를 두 번 담은 이벤트 묶음을 한 번 보내면", target_fixture="sent")
def send_bundle_with_same_id(c1, product_a):
    event = new_event("product_view", product_a["id"], product_a["price"])
    return Sent([event, event], [post_events(c1["accessToken"], [event, event])])


@when("C1이 이벤트 ID E1로 발생 시각만 다른 이벤트를 다시 보내면", target_fixture="sent")
def resend_with_other_time(c1, e1):
    first_time = datetime.fromisoformat(e1["occurredAt"].replace("Z", "+00:00"))
    later = new_event(
        e1["eventType"], e1["productId"], e1["presentedPrice"],
        occurred_at=first_time + timedelta(hours=1), event_id=e1["id"],
    )
    return Sent([later], [post_events(c1["accessToken"], [later])])


@when("C1이 같은 Idempotency-Key K1로 다시 구매를 요청하면")
def reorder_with_same_key(c1, product_a, k1):
    place_order(c1["accessToken"], product_a["id"], k1["quantity"], k1["key"])


# ---- Then ----

@then(parsers.parse("저장된 {event_type} 이벤트는 {count:d}건이다"))
def stored_events_of_type(db, c1, event_type, count):
    stored = _count(
        db, 'select count(*) from "behaviorEvent" where "consumerId" = %s and "eventType" = %s', c1["id"], event_type
    )
    assert stored == count


@then("저장된 이벤트에 이벤트 ID, 소비자 ID, 상품 ID, 제시 가격, 발생 시각, 수신 시각이 모두 있다")
def stored_event_has_common_fields(db, c1, product_a, sent):
    sent_event = sent.last_event
    row = db.execute(
        'select id, "consumerId", "productId", "presentedPrice", "occurredAt", "receivedAt" '
        'from "behaviorEvent" where id = %s',
        (sent_event["id"],),
    ).fetchone()
    assert row is not None and None not in row
    assert (str(row[0]), str(row[1]), str(row[2]), row[3]) == (
        sent_event["id"], c1["id"], product_a["id"], product_a["price"],
    )
    assert iso_utc(row[4]) == sent_event["occurredAt"]


@then(parsers.parse("저장된 이벤트의 연령대는 {age_group}이고 성별은 {gender}다"))
def stored_events_have_profile(db, c1, age_group, gender):
    rows = db.execute(
        'select "ageGroup", gender from "behaviorEvent" where "consumerId" = %s', (c1["id"],)
    ).fetchall()
    assert rows, "저장된 이벤트가 없다"
    assert set(rows) == {(age_group, gender)}


@then("그 이벤트의 상품 ID, 제시 가격, 수량은 주문 항목과 같다")
def purchase_event_matches_order_item(db, order):
    item = order["items"][0]
    row = db.execute(
        'select "productId", "presentedPrice", quantity from "behaviorEvent" '
        'where "virtualOrderId" = %s and "eventType" = \'virtual_purchase\'',
        (order["id"],),
    ).fetchone()
    assert row is not None
    assert (str(row[0]), row[1], row[2]) == (item["productId"], item["presentedPrice"], item["quantity"])


@then(parsers.parse("그 이벤트 ID로 저장된 이벤트는 {count:d}건이다"))
def stored_events_by_id(db, sent, count):
    assert _count(db, 'select count(*) from "behaviorEvent" where id = %s', sent.last_event["id"]) == count


@then(parsers.parse("응답 상태 코드는 {status:d}이다"))
def response_status(sent, status):
    assert sent.last_response.status_code == status


@then(parsers.parse("오류 코드는 {code}다"))
def error_code(sent, code):
    assert sent.last_response.json()["error"]["code"] == code


@then(parsers.parse("응답의 중복 건수 합계는 {duplicates:d}다"))
def duplicate_total(sent, duplicates):
    assert sum(len(response.json()["duplicates"]) for response in sent.responses) == duplicates


@then(parsers.parse("응답의 저장 건수는 {saved:d}이고 중복 건수는 {duplicates:d}이다"))
def saved_and_duplicates(sent, saved, duplicates):
    body = sent.last_response.json()
    assert (len(body["saved"]), len(body["duplicates"])) == (saved, duplicates)


@then("이벤트 ID E1의 발생 시각은 처음 보낸 값이다")
def first_occurred_at_kept(db, e1):
    stored = db.execute('select "occurredAt" from "behaviorEvent" where id = %s', (e1["id"],)).fetchone()[0]
    assert iso_utc(stored) == e1["occurredAt"]


@then(parsers.parse("C1의 가상 주문은 {count:d}건이다"))
def orders_of_c1(db, c1, count):
    assert _count(db, 'select count(*) from "virtualOrder" where "consumerId" = %s', c1["id"]) == count
