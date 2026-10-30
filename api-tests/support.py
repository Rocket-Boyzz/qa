"""api-tests 공용 함수. 서버 주소·서명 키는 환경변수로 바꿀 수 있고, 없으면 테스트 환경 기본값을 쓴다(docs/test-env.md)."""
import base64
import hashlib
import hmac
import json
import os
import time
import uuid

import requests

# 테스트 환경 전용 더미 값. docker-compose.test.yml·scripts/test-env.sh의 기본값과 같다(127.0.0.1에만 열리는 임시 환경).
JWT_SECRET = os.environ.get("JWT_SECRET", "qa-test-only-jwt-secret-0123456789abcdef")
OPERATOR_PASSWORD = os.environ.get("OPERATOR_PASSWORD", "qa-test-only-operator-pw")
BACKEND_URL = os.environ.get("BACKEND_URL", "http://localhost:8080")
AI_URL = os.environ.get("AI_URL", "http://localhost:8000")
API = f"{BACKEND_URL}/api/v1"
TIMEOUT_SECONDS = 10


def api(method: str, path: str, token: str | None = None, **kwargs) -> requests.Response:
    """backend /api/v1 호출. path는 /products처럼 /api/v1 뒤부터 쓴다."""
    headers = kwargs.pop("headers", {})
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return requests.request(method, f"{API}{path}", headers=headers, timeout=TIMEOUT_SECONDS, **kwargs)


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
