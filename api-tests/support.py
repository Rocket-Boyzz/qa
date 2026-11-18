"""api-tests 공용 함수. 서버 주소·서명 키는 환경변수로 바꿀 수 있고, 없으면 테스트 환경 기본값을 쓴다(docs/test-env.md)."""
import base64
import functools
import hashlib
import hmac
import json
import os
import random
import subprocess
import time
import uuid
from datetime import datetime, timezone

import pytest
import requests

# 대상 환경. local은 docker-compose.test.yml 임시 환경(기본), dev는 배포된 dev 서버다(.github/workflows/test-dev.yml).
# dev에서 할 수 없는 단계(DB 직접 조회, ai 컨테이너 로그)는 skip_on_dev로 이유를 남기고 건너뛴다.
TEST_TARGET = os.environ.get("TEST_TARGET", "local")
ON_DEV = TEST_TARGET == "dev"
# 테스트가 만든 기업·상품 이름 앞에 붙인다. dev에서 사람이 만든 데이터와 구분한다.
NAME_PREFIX = "[QA]"

# 테스트 환경 전용 더미 값. docker-compose.test.yml·scripts/test-env.sh의 기본값과 같다(127.0.0.1에만 열리는 임시 환경).
# dev는 워크플로가 qa Environment dev의 Secret으로 넣는다.
JWT_SECRET = os.environ.get("JWT_SECRET", "qa-test-only-jwt-secret-0123456789abcdef")
OPERATOR_PASSWORD = os.environ.get("OPERATOR_PASSWORD", "qa-test-only-operator-pw")
OPERATOR_LOGIN_ID = os.environ.get("OPERATOR_LOGIN_ID", "qa_operator")  # test-data/seed.sql
# DB 접속 정보. 이벤트·주문 저장 결과를 직접 조회한다. 환경변수 이름은 libpq 표준(PGHOST 등)이다.
DB_CONNECT = {
    "host": os.environ.get("PGHOST", "127.0.0.1"),
    "port": os.environ.get("PGPORT", "5432"),
    "dbname": os.environ.get("PGDATABASE", "naeil"),
    "user": os.environ.get("PGUSER", "naeil"),
    "password": os.environ.get("PGPASSWORD", "qa-test-only-db-pw"),
}
BACKEND_URL = os.environ.get("BACKEND_URL", "http://localhost:8080")
AI_URL = os.environ.get("AI_URL", "http://localhost:8000")
API = f"{BACKEND_URL}/api/v1"
TIMEOUT_SECONDS = 10


def skip_on_dev(reason: str) -> None:
    """dev 서버에서는 확인할 수 없는 단계면 시나리오를 건너뛴다. local에서는 아무것도 하지 않는다."""
    if ON_DEV:
        pytest.skip(f"dev에서 확인할 수 없음: {reason}")


def api(method: str, path: str, token: str | None = None, **kwargs) -> requests.Response:
    """backend /api/v1 호출. path는 /products처럼 /api/v1 뒤부터 쓴다."""
    headers = kwargs.pop("headers", {})
    if token:
        headers["Authorization"] = f"Bearer {token}"
    response = requests.request(method, f"{API}{path}", headers=headers, timeout=TIMEOUT_SECONDS, **kwargs)
    # RESULTS_DIR가 있으면 응답 시간을 남긴다(폴더 만들기·비우기는 conftest.py). scripts/metrics_summary.py가 API별 p95로 바꾼다.
    if results_dir := os.environ.get("RESULTS_DIR"):
        record = {"method": method.upper(), "path": f"/api/v1{path}", "status": response.status_code,
                  "ms": round(response.elapsed.total_seconds() * 1000, 1)}
        with open(os.path.join(results_dir, "http.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")
    return response


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def sign_signup_token(provider: str = "kakao", provider_uid: str | None = None, ttl_seconds: int = 600) -> str:
    """backend와 같은 JWT_SECRET(compose 기본값)으로 가입용 토큰(HS256)을 직접 서명한다.

    소비자 로그인은 카카오·네이버·구글 소셜 로그인뿐이라 외부 제공자 없이는 토큰을 얻을 수 없다. 테스트 환경에서는 제공자 호출 없이
    이 토큰으로 PUT /consumers/me/profile(가입 완료)을 불러 실제 가입 경로로 소비자와 accessToken을 얻는다.
    클레임은 backend JwtTokenService의 가입용 토큰과 같다(typ=signup, provider, providerUid, iat, exp).
    """
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    claims = {
        "iat": now,
        "exp": now + ttl_seconds,
        "typ": "signup",
        "provider": provider,
        "providerUid": provider_uid or f"qa-{uuid.uuid4()}",
    }
    signing_input = ".".join(_b64url(json.dumps(part, separators=(",", ":")).encode()) for part in (header, claims))
    signature = hmac.new(JWT_SECRET.encode(), signing_input.encode(), hashlib.sha256).digest()
    return f"{signing_input}.{_b64url(signature)}"


def signup_consumer(age_group: str = "20대", gender: str = "여") -> dict:
    """새 소비자를 가입시키고 {id, nickname, ageGroup, gender, accessToken}을 돌려준다. 개인정보 없이 연령대·성별만 쓴다."""
    body = {"nickname": f"qa-{uuid.uuid4().hex[:8]}", "ageGroup": age_group, "gender": gender}
    response = api("PUT", "/consumers/me/profile", token=sign_signup_token(), json=body)
    assert response.status_code == 200, response.text
    return response.json()


@functools.cache
def reference_products() -> dict:
    """문장의 "진열 중인 (기존) 상품 A·B"로 쓸 실제 진열 상품 두 개와 그 세부 카테고리.

    local은 시드 상품(test-data/seed.sql, QA 샘플 상품 A 3,000원·B 4,500원)이 뽑히고, dev는 QA 시드가 없어 실제 등록 상품에서 고른다.
    대표 이미지가 있는 기존 상품(existing)이 두 개 이상인 세부 카테고리 중 번호가 가장 작은 것을 쓰고, 이름순으로 A·B를 정한다.
    테스트가 만드는 상품(create_draft)도 이 세부 카테고리에 넣는다(수정본은 세부 카테고리만 받는다).
    돌려주는 값: {"A": 상세 응답(description 포함), "B": 목록 항목, "categoryId": 세부 카테고리}
    """
    token = signup_consumer()["accessToken"]
    by_category: dict[int, list[dict]] = {}
    cursor = None
    while True:
        response = api("GET", "/products", token=token, params={"size": 100, **({"cursor": cursor} if cursor else {})})
        assert response.status_code == 200, response.text
        page = response.json()
        for item in page["items"]:
            if item["productType"] == "existing" and item["imageUrl"]:
                by_category.setdefault(item["categoryId"], []).append(item)
        cursor = page["nextCursor"]
        if not cursor:
            break
    categories = {c["id"]: c for c in api("GET", "/categories", token=token).json()["items"]}
    candidates = sorted(category for category, items in by_category.items()
                        if len(items) >= 2 and categories.get(category, {}).get("depth") == 3)
    assert candidates, "대표 이미지가 있는 진열 중 기존 상품이 같은 세부 카테고리에 두 개 이상 없다(local은 test-data/seed.sql을 넣었는지 확인)."
    category_id = candidates[0]
    a, b = sorted(by_category[category_id], key=lambda item: item["name"])[:2]
    detail = api("GET", f"/products/{a['id']}", token=token)
    assert detail.status_code == 200, detail.text
    return {"A": detail.json(), "B": b, "categoryId": category_id}


def check_sentence_price(product: dict, sentence_price: str) -> None:
    """문장의 가격(예: "3,000")과 상품 가격을 맞춰 본다. dev는 실제 상품이라 가격이 문장과 달라 확인하지 않고, 이어지는 단계는 실제 가격을 쓴다."""
    if not ON_DEV:
        assert product["price"] == int(sentence_price.replace(",", "")), product


def now_utc() -> datetime:
    """초 단위로 자른 현재 UTC 시각. 이벤트 발생 시각을 DB 값과 정확히 비교하려고 마이크로초를 버린다."""
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso_utc(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def new_event(event_type: str, product_id: str, presented_price: int, occurred_at: datetime | None = None,
              event_id: str | None = None, **extra) -> dict:
    """POST /events 본문의 이벤트 하나. 이벤트 ID는 브라우저가 만든다(ADR-015). extra는 그대로 덧붙인다(클라이언트가 보낸 속성 테스트용)."""
    return {
        "id": event_id or str(uuid.uuid4()),
        "eventType": event_type,
        "productId": product_id,
        "presentedPrice": presented_price,
        "occurredAt": iso_utc(occurred_at or now_utc()),
        **extra,
    }


def post_events(token: str, events: list[dict]) -> requests.Response:
    return api("POST", "/events", token=token, json={"events": events})


def place_order(token: str, product_id: str, quantity: int, idempotency_key: str | None = None) -> requests.Response:
    """바로 구매(purchasePath=direct) 가상 주문 하나. Idempotency-Key는 backend가 아직 읽지 않지만(ROC-126) 명세대로 항상 보낸다."""
    body = {"purchasePath": "direct", "items": [{"productId": product_id, "quantity": quantity}], "payLabel": "가상 카드"}
    headers = {"Idempotency-Key": idempotency_key or f"qa-{uuid.uuid4()}"}
    return api("POST", "/virtual-orders", token=token, json=body, headers=headers)


# ---- 기업·상품 등록(진열) ----

# 1x1 PNG. backend는 확장자·Content-Type이 아니라 파일 앞·끝 바이트로 형식을 판정하므로 진짜 PNG여야 한다.
TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
)


def fake_biz_reg_no() -> str:
    """검증 숫자까지 맞는 가짜 사업자등록번호(숫자 10자리). backend가 마지막 자리를 검사한다(ROC-108). 실제 사업자번호가 아니다."""
    digits = [random.randrange(10) for _ in range(9)]
    total = sum(d * w for d, w in zip(digits, (1, 3, 7, 1, 3, 7, 1, 3, 5))) + digits[8] * 5 // 10
    return "".join(map(str, digits)) + str((10 - total % 10) % 10)


def signup_company() -> dict:
    """새 기업을 가입시키고 {accessToken, company}를 돌려준다. 사업자번호는 가짜 숫자 10자리, 아이디는 무작위다."""
    password = uuid.uuid4().hex
    body = {
        "name": f"{NAME_PREFIX} 테스트 기업",
        "bizRegNo": fake_biz_reg_no(),
        "loginId": f"qa_{uuid.uuid4().hex[:8]}",
        "password": password,
        "passwordConfirm": password,
    }
    response = api("POST", "/companies", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def operator_token() -> str:
    """시드 운영자(OPERATOR_LOGIN_ID, 기본 qa_operator)로 로그인해 accessToken을 돌려준다."""
    response = api("POST", "/operators/login", json={"loginId": OPERATOR_LOGIN_ID, "password": OPERATOR_PASSWORD})
    assert response.status_code == 200, response.text
    return response.json()["accessToken"]


def create_draft(company_token: str, entry_path: str = "direct", **revision_overrides) -> dict:
    """상품 등록 건 하나를 만들고 대표 이미지 업로드, 수정본 저장까지 끝낸다. 진열 요청 직전 상태이며 {id, name, price}를 돌려준다.

    revision_overrides는 수정본 필드를 바꾼다(예: 아이디어 분석 경로에서 기업이 고친 categoryId·description).
    """
    created = api("POST", "/product-drafts", token=company_token, json={"entryPath": entry_path})
    assert created.status_code == 201, created.text
    draft_id = created.json()["id"]
    image = api("POST", "/product-images", token=company_token, files={"file": ("qa.png", TINY_PNG, "image/png")})
    assert image.status_code == 201, image.text
    name = f"{NAME_PREFIX} 등록 상품 {uuid.uuid4().hex[:8]}"
    revision = {
        "name": name,
        "categoryId": reference_products()["categoryId"],
        "price": 2900,
        "totalAmount": 500,  # backend ROC-180: 전체 중량 필수
        "unitLabel": "500g",
        "keyFeatures": "산지에서 바로 보내는 사과",  # backend ROC-172: companyDescription 대신 keyFeatures·description이 필수
        "description": "QA 테스트용 사과 상품 설명",
        "keywords": ["사과"],
        "mainProductImageId": image.json()["id"],
        **revision_overrides,
    }
    saved = api("POST", f"/product-drafts/{draft_id}/revisions", token=company_token, json=revision)
    assert saved.status_code == 201, saved.text
    return {"id": draft_id, "name": name, "price": revision["price"]}


# 테스트가 진열한 상품. 세션이 끝나면 내린다(conftest의 hide_listed_products). dev 장보기에 테스트 상품이 남지 않게 한다.
_REVIEW_OWNERS: dict[str, str] = {}  # 심사 ID → 진열을 요청한 기업 토큰
LISTED_PRODUCTS: list[tuple[str, str]] = []  # (기업 토큰, 상품 ID)


def submit_draft(company_token: str, draft_id: str) -> str:
    """진열을 요청하고 심사 ID(productReviewId)를 돌려준다. 이 뒤 등록 건 상태는 pending이다."""
    response = api("POST", f"/product-drafts/{draft_id}/submit", token=company_token,
                   headers={"Idempotency-Key": f"qa-submit-{uuid.uuid4()}"})
    assert response.status_code == 201, response.text
    review_id = response.json()["productReviewId"]
    _REVIEW_OWNERS[review_id] = company_token
    return review_id


def approve_review(review_id: str) -> str:
    """운영자가 심사를 승인하고 진열된 상품 ID를 돌려준다."""
    response = api("POST", f"/operator/product-reviews/{review_id}/approve", token=operator_token())
    assert response.status_code == 200, response.text
    product_id = response.json()["productId"]
    if review_id in _REVIEW_OWNERS:
        LISTED_PRODUCTS.append((_REVIEW_OWNERS[review_id], product_id))
    return product_id


def hide_listed_products() -> list[str]:
    """테스트가 진열한 상품을 모두 내린다(PATCH /company/products/{id}, ROC-131). 내리지 못한 상품 ID를 돌려준다.

    테스트가 이미 내린 상품은 다시 내려도 hidden 그대로라 결과만 확인한다.
    """
    failed = []
    for token, product_id in LISTED_PRODUCTS:
        response = api("PATCH", f"/company/products/{product_id}", token=token, json={"status": "hidden"})
        if response.status_code != 200:
            failed.append(f"{product_id} ({response.status_code})")
    LISTED_PRODUCTS.clear()
    return failed


def list_new_product(company_token: str) -> dict:
    """기업이 새 상품을 등록·진열 요청하고 운영자가 승인해 진열 중인 상품 {id, name, price}를 돌려준다."""
    draft = create_draft(company_token)
    product_id = approve_review(submit_draft(company_token, draft["id"]))
    return {"id": product_id, "name": draft["name"], "price": draft["price"]}


# ---- AI 작업 ----

# local은 LLM mock이라 몇 초면 끝난다. dev는 실제 LLM·네이버 조회라 길게 잡는다(워크플로가 지정).
JOB_TIMEOUT_SECONDS = float(os.environ.get("AI_JOB_TIMEOUT_SECONDS", "60"))
AI_CONTAINER = os.environ.get("AI_CONTAINER", "naeil-qa-ai-1")  # docker-compose.test.yml의 name: naeil-qa
AI_INSIGHT_LOG = '"POST /ai/v1/insights '  # uvicorn 접근 로그 한 줄의 요청 부분


def wait_job(token: str, job_id: str) -> dict:
    """GET /ai-jobs/{jobId}를 COMPLETED·FAILED가 될 때까지 부른다. 마지막 응답 본문을 돌려준다."""
    deadline = time.monotonic() + JOB_TIMEOUT_SECONDS
    while True:
        response = api("GET", f"/ai-jobs/{job_id}", token=token)
        assert response.status_code == 200, response.text
        body = response.json()
        if body["status"] in ("COMPLETED", "FAILED") or time.monotonic() > deadline:
            return body
        time.sleep(1)


def ai_insight_requests() -> int:
    """ai 컨테이너가 지금까지 받은 인사이트 접수 요청 수. uvicorn 접근 로그는 stderr로 나온다.

    ponytail: 컨테이너 전체 줄 수라 같은 환경에 다른 테스트가 동시에 인사이트를 요청하면 차이가 틀어진다. CI는 순서대로 돌아 문제없다.
    """
    skip_on_dev("AI 서버 접근 로그(dev AI 서버는 외부에 열려 있지 않음)")
    logs = subprocess.run(["docker", "logs", AI_CONTAINER], capture_output=True, text=True, check=True)
    return (logs.stdout + logs.stderr).count(AI_INSIGHT_LOG)
