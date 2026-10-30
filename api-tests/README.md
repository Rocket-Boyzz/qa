# API 통합 테스트

pytest로 서비스 경계를 넘는 API 동작을 검증합니다. 단일 서비스 내부 로직은 각 개발 레포의 단위 테스트에서 다룹니다.

## 대상

- 브라우저 → Spring Boot(`/api/v1`) → FastAPI(`/ai/v1`) 연결, 비동기 작업(202 + jobId) 조회 흐름
- 인증·권한: 타 역할·타 기업 데이터 접근 403
- 공통 오류 형식(`error.code`, `requestId`, `details.traceId`)과 상태 코드
- 이벤트 수집 API: 같은 이벤트 ID 재전송 시 1건만 저장
- 데이터 정확성: API가 반환한 지표와 원천 DB(`behaviorEvent`) 독립 재계산 비교

## 실행

서비스를 먼저 띄웁니다([`docs/test-env.md`](../docs/test-env.md)).

```bash
scripts/test-env.sh up
python3 -m venv .venv && .venv/bin/pip install -r api-tests/requirements.txt   # 처음 한 번
set -a; . ./.env.test; set +a
.venv/bin/python -m pytest api-tests
```

| 환경변수 | 내용 | 기본값 |
|---|---|---|
| `JWT_SECRET` | 가입용 토큰 서명 키(backend와 같은 값). `.env.test` | 필수 |
| `OPERATOR_PASSWORD` | 시드 운영자 비밀번호. `.env.test` | 운영자 로그인 테스트에 필요 |
| `BACKEND_URL`, `AI_URL` | 대상 서버 주소 | `http://localhost:8080`, `http://localhost:8000` |

| 파일 | 내용 |
|---|---|
| `test_smoke.py` | 환경이 살아 있는지: 서비스 응답, 시드 상품, 소비자·기업·운영자 계정 얻기 |
| `support.py` | 공용 함수: backend 호출, 가입용 토큰 서명, 소비자 가입 |
| `conftest.py` | 공용 fixture: 20대 여성 소비자 |
