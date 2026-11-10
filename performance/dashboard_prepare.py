"""TC-DASH-015 측정용 기준 데이터를 API로 만들고, JMeter·화면 측정이 읽을 속성 파일을 쓴다(performance/README.md).

기업 가입 → 상품 등록·진열(운영자 승인) → 소비자 N명 가입 → 노출·조회 이벤트(POST /events, 과거 occurredAt) → 가상 주문(POST /virtual-orders).
API로 맞출 수 없는 두 가지만 api-tests/test_dashboard.py와 같은 방식으로 DB에서 고친다: 진열일(product.listedAt, 승인한 날이라)과
가상 주문이 만든 구매 이벤트의 occurredAt(서버 현재 시각이라). 마지막에 metrics 응답이 아래 기대값과 같은지 확인한다.

소비자 i(0부터)의 이벤트. 기본값(1000명·28일)이면 손으로 다시 셀 수 있다.
- 연령대 AGE_GROUPS[i % 5], 성별 GENDERS[(i // 5) % 2] → 10칸에 100명씩
- 진열일 + (i % days)일 11:00 KST에 노출 1건, 이어서 10분 간격으로 조회 1 + (i // 10) % 5건 → 조회 3,000건(1~5건이 같은 수)
- i % 20 < 3이면 첫 조회 2시간 뒤 가상 구매 1건 → 구매자 150명, 구매 150건, 전환율 15%
- 이벤트 합계 4,150건(노출 1,000 + 조회 3,000 + 구매 150)

    .venv/bin/python performance/dashboard_prepare.py            # 데이터 만들기(약 1분) + 속성 파일
    .venv/bin/python performance/dashboard_prepare.py --login    # 같은 상품으로 토큰만 새로(accessToken 30분)
"""
import argparse
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

import psycopg

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api-tests"))
from support import (  # noqa: E402
    BACKEND_URL, DB_CONNECT, api, fake_biz_reg_no, list_new_product, new_event, place_order, post_events, signup_consumer,
)

PROPERTIES = ROOT / "performance/results/dashboard.properties"
KST = timezone(timedelta(hours=9))
AGE_GROUPS = ["10대", "20대", "30대", "40대", "50대+"]
GENDERS = ["여", "남"]


def login(login_id: str, password: str) -> str:
    response = api("POST", "/companies/login", json={"loginId": login_id, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["accessToken"]


def signup_company() -> tuple[str, str]:
    """support.signup_company와 같지만 화면 로그인에 쓸 아이디·비밀번호를 돌려준다."""
    login_id, password = f"qa_perf_{uuid.uuid4().hex[:8]}", uuid.uuid4().hex
    body = {"name": "QA 성능 측정 기업", "bizRegNo": fake_biz_reg_no(), "loginId": login_id,
            "password": password, "passwordConfirm": password}
    response = api("POST", "/companies", json=body)
    assert response.status_code == 201, response.text
    return login_id, password


def viewer(i: int, product: dict, listed_day: datetime, days: int, db) -> dict:
    """소비자 i 한 명의 가입·이벤트·구매. 만든 건수를 돌려준다."""
    consumer = signup_consumer(AGE_GROUPS[i % 5], GENDERS[(i // 5) % 2])
    first = listed_day + timedelta(days=i % days, hours=1)  # 진열일 10:00 → 그날 11:00
    views = 1 + (i // 10) % 5
    events = [new_event("impression", product["id"], product["price"], first - timedelta(minutes=1))]
    events += [new_event("product_view", product["id"], product["price"], first + timedelta(minutes=10 * k))
               for k in range(views)]
    assert post_events(consumer["accessToken"], events).status_code == 202
    bought = i % 20 < 3
    if bought:
        order = place_order(consumer["accessToken"], product["id"], 1)
        assert order.status_code == 201, order.text
        db.execute('update "behaviorEvent" set "occurredAt" = %s where "virtualOrderId" = %s',
                   (first + timedelta(hours=2), order.json()["id"]))
    return {"views": views, "bought": bought}


def prepare(viewers: int, days: int) -> dict:
    login_id, password = signup_company()
    token = login(login_id, password)
    product = list_new_product(token)
    today = datetime.now(KST).replace(hour=0, minute=0, second=0, microsecond=0)
    listed_day = today - timedelta(days=days) + timedelta(hours=10)  # 운영 기간: 진열일 ~ 오늘(days + 1일)
    with psycopg.connect(**DB_CONNECT, autocommit=True) as db:
        db.execute('update product set "listedAt" = %s where id = %s', (listed_day, product["id"]))
        # ponytail: 연결 하나를 스레드 8개가 나눠 쓴다(psycopg 연결은 스레드 안전, 쿼리는 차례로). 느리면 스레드별 연결로
        with ThreadPoolExecutor(max_workers=8) as pool:
            made = list(pool.map(lambda i: viewer(i, product, listed_day, days, db), range(viewers)))

    expected = {"views": sum(m["views"] for m in made), "purchases": sum(m["bought"] for m in made),
                "uniqueViewers": viewers, "uniqueBuyers": sum(m["bought"] for m in made)}
    response = api("GET", f"/company/products/{product['id']}/metrics", token=token)
    assert response.status_code == 200, response.text
    core = response.json()["core"]
    actual = {key: core[key] for key in expected}
    assert actual == expected, f"metrics core {actual} != 기대값 {expected}"
    print(f"기준 데이터: 소비자 {viewers}명, 운영 {days + 1}일, 이벤트 {viewers + expected['views'] + expected['purchases']}건, "
          f"core {actual}, 전환율 {response.json()['conversionRate']}")
    return {"productId": product["id"], "loginId": login_id, "password": password, "token": token}


def write(values: dict) -> None:
    url = urlsplit(BACKEND_URL)
    values = {"protocol": url.scheme, "host": url.hostname, "port": url.port or 80, **values}
    PROPERTIES.parent.mkdir(parents=True, exist_ok=True)
    PROPERTIES.write_text("".join(f"{key}={value}\n" for key, value in values.items()))
    print(f"속성 파일: {PROPERTIES}")


def read() -> dict:
    return dict(line.split("=", 1) for line in PROPERTIES.read_text().splitlines() if "=" in line)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--viewers", type=int, default=1000, help="고유 조회자 수(기본 1000)")
    parser.add_argument("--days", type=int, default=28, help="진열일이 오늘보다 며칠 전인가(기본 28 = 4주)")
    parser.add_argument("--login", action="store_true", help="데이터는 그대로 두고 속성 파일의 기업으로 토큰만 새로 받는다")
    args = parser.parse_args()
    if args.login:
        values = read()
        write({**values, "token": login(values["loginId"], values["password"])})
    else:
        write(prepare(args.viewers, args.days))
