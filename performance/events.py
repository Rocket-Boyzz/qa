"""TC-EVT-007 이벤트 정상 수집률(NFR-001) 준비와 판정. 실행은 performance/events.sh, 설명은 performance/README.md.

    prepare  기업 가입 → 상품 N개 진열(운영자 승인) → 소비자 M명 가입 → results/events.properties(JMeter가 읽는다)
    check    JMeter 결과(results/events.jtl)의 보낸 요청과 DB behaviorEvent를 대조해 조회·가상 구매 수집률을 낸다.
             둘 중 하나라도 99% 미만이면 종료 코드 1.

상세 조회는 POST /events로, 가상 구매는 POST /virtual-orders로 보낸다. 가상 구매 이벤트는 브라우저가 보낼 수 없고 가상 주문이
같은 트랜잭션에서 기록한다(ADR-028, TC-EVT-001). 그래서 조회는 보낸 이벤트 ID, 구매는 이번 소비자들의 virtual_purchase 행으로 센다.
"""
import argparse
import csv
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

import psycopg

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api-tests"))
from support import BACKEND_URL, DB_CONNECT, list_new_product, signup_company, signup_consumer  # noqa: E402

RESULTS = ROOT / "performance/results"
PROPERTIES = RESULTS / "events.properties"
JTL = RESULTS / "events.jtl"
THRESHOLD = 0.99
AGE_GROUPS = ["10대", "20대", "30대", "40대", "50대+"]
GENDERS = ["여", "남"]


def prepare(consumers: int, products: int) -> None:
    company_token = signup_company()["accessToken"]
    listed = [list_new_product(company_token) for _ in range(products)]
    people = [signup_consumer(AGE_GROUPS[i % 5], GENDERS[(i // 5) % 2]) for i in range(consumers)]
    url = urlsplit(BACKEND_URL)
    values = {"protocol": url.scheme, "host": url.hostname, "port": url.port or 80,
              "consumers": consumers, "products": products, "price": listed[0]["price"],
              "consumerIds": ",".join(p["id"] for p in people)}
    values |= {f"token{i}": p["accessToken"] for i, p in enumerate(people, 1)}  # JMeter 스레드 번호(1부터) = 소비자
    values |= {f"product{i}": p["id"] for i, p in enumerate(listed, 1)}
    RESULTS.mkdir(parents=True, exist_ok=True)
    PROPERTIES.write_text("".join(f"{key}={value}\n" for key, value in values.items()))
    print(f"준비: 진열 상품 {products}개, 소비자 {consumers}명 → {PROPERTIES}")


def report(name: str, rows: list[dict], stored: int, missing_ok: list[dict]) -> bool:
    """한 종류의 결과를 출력하고 기준을 넘었는지 돌려준다."""
    sent = len(rows)
    errors = Counter(r["responseCode"] for r in rows if r["success"] != "true")
    rate = stored / sent if sent else 0.0
    passed = sent > 0 and rate >= THRESHOLD
    print(f"{name}: 보냄 {sent}건, 저장 {stored}건, 수집률 {rate:.2%} → {'통과' if passed else '실패'}")
    print(f"  성공 응답인데 저장 안 됨 {len(missing_ok)}건, 오류 응답 {sum(errors.values())}건 {dict(errors) or ''}")
    return passed


def check() -> bool:
    values = dict(line.split("=", 1) for line in PROPERTIES.read_text().splitlines() if "=" in line)
    rows = list(csv.DictReader(JTL.open(encoding="utf-8")))
    views = [r for r in rows if r["label"] == "event-view"]
    orders = [r for r in rows if r["label"] == "order"]
    with psycopg.connect(**DB_CONNECT) as db:
        stored_views = {str(r[0]) for r in db.execute(
            'select id from "behaviorEvent" where "eventType" = \'product_view\' and id = any(%s::uuid[])',
            ([r["eventId"] for r in views],))}
        # prepare가 매번 새 소비자를 만들므로 이 소비자들의 구매 이벤트 = 이번 실행이 만든 것
        stored_orders = {str(r[0]) for r in db.execute(
            'select "virtualOrderId" from "behaviorEvent" where "eventType" = \'virtual_purchase\' '
            'and "consumerId" = any(%s::uuid[])', (values["consumerIds"].split(","),))}
    ok = lambda r: r["success"] == "true"  # noqa: E731
    view_passed = report("상세 조회(product_view)", views, len(stored_views),
                         [r for r in views if ok(r) and r["eventId"] not in stored_views])
    order_passed = report("가상 구매(virtual_purchase)", orders, len(stored_orders),
                          [r for r in orders if ok(r) and r["orderId"] not in stored_orders])
    return view_passed and order_passed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("step", choices=["prepare", "check"])
    parser.add_argument("--consumers", type=int, default=5, help="동시 소비자 수 = JMeter 스레드 수(기본 5)")
    parser.add_argument("--products", type=int, default=3, help="진열 상품 수(기본 3)")
    args = parser.parse_args()
    if args.step == "prepare":
        prepare(args.consumers, args.products)
    else:
        sys.exit(0 if check() else 1)
