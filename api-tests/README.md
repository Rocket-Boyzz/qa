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
.venv/bin/python -m pytest api-tests
```

| 환경변수 | 내용 | 기본값 |
|---|---|---|
| `JWT_SECRET` | 가입용 토큰 서명 키(backend와 같은 값) | 테스트 환경 더미 기본값(`support.py`) |
| `OPERATOR_PASSWORD` | 운영자 비밀번호(임시 환경은 시드, dev는 QA 관리자 계정) | 테스트 환경 더미 기본값 |
| `BACKEND_FEATURES_DIR` | backend `.feature` 복사본 폴더(미구현 시나리오 skip 판단) | `../backend/src/test/resources/features` |
| `BACKEND_URL`, `AI_URL` | 대상 서버 주소 | `http://localhost:8080`, `http://localhost:8000` |
| `PGHOST` `PGPORT` `PGDATABASE` `PGUSER` `PGPASSWORD` | DB 접속 정보(이벤트·주문 저장 결과 조회) | `127.0.0.1:5432`, `naeil`, 더미 비밀번호(`support.py`) |
| `TEST_TARGET` | 대상 환경. `dev`면 dev에서 할 수 없는 단계(DB 직접 조회, AI 서버 로그, 네이버 키 없음 전제)를 이유와 함께 건너뛴다 | `local` |
| `OPERATOR_LOGIN_ID` | 운영자 아이디(같음) | `qa_operator` |
| `AI_JOB_TIMEOUT_SECONDS` | AI 작업 완료를 기다리는 시간. dev(실제 LLM)는 워크플로가 늘린다 | `60` |
| `RESULTS_DIR` | 있으면 시나리오별 결과를 `api.json`으로 남긴다(`scripts/results_summary.py`가 TC별 표로 바꿈) | 없음 |

| 파일 | 내용 |
|---|---|
| `test_smoke.py` | 환경이 살아 있는지: 서비스 응답, 기준 상품 A·B(`reference_products`), 소비자·기업·운영자 계정 얻기 |
| `test_event.py` | `test-cases/event.feature`의 `@API` 시나리오(TC-EVT-001·003) 연결 코드 |
| `test_product_register.py` | `product-register.feature`의 `@API` 시나리오(TC-REG-007, AC-07): 승인 전 상품의 상세 주소 404·이벤트 거부 |
| `test_shopping.py` | `shopping.feature`의 `@API` 시나리오(TC-SHOP-012, NFR-006): 타인 가상 주문 상세 403·주문 목록엔 본인 주문만 |
| `test_auth.py` | `auth.feature`의 `@API` 시나리오 중 TC-AUTH-007(AC-10): 기업 간 대시보드 접근 403·자사 200. TC-AUTH-009는 backend `@todo`라 skip |
| `test_dashboard.py` | `dashboard.feature`의 `@API` 시나리오 중 backend 구현분(TC-DASH-003·004·005·006, AC-09): 기업 가입→등록→승인으로 진열하고 이벤트·주문 뒤 metrics 확인 |
| `test_ai_insight.py` | `ai-insight.feature`의 `@API` 시나리오 중 TC-AI-001(접수 202·실행 ID), TC-AI-015(조회자 0명 NO_DATA·AI 미호출, 1명 소표본 접수). backend 복사본에 없으면 skip. TC-AI-003·014·016은 LLM mock으로 재현할 수 없어 `QA_PENDING` |
| `test_ai_register.py` | `ai-register.feature`의 `@API` 시나리오(TC-AIREG-009): 네이버 키가 없어 모든 요소 조회가 실패한 1차 분석 결과에 트렌드 수치가 없다 |
| `support.py` | 공용 함수: backend 호출, 가입용 토큰 서명, 소비자 가입, 이벤트·주문 요청, AI 작업 대기, ai 인사이트 접수 수 |
| `conftest.py` | 공용 fixture(소비자, DB 연결)와 `@API` 시나리오 선택·알려진 backend 미구현 표시 |

## `.feature` 시나리오 실행 방식

qa의 `@API` 시나리오는 **pytest-bdd로 `test-cases/*.feature` 원본을 그대로 읽어** 실행합니다(복사하지 않음, `@todo` 없음).

- 이유: ADR-024는 `.feature`의 문장 하나를 계층별 실행기가 실행하도록 정했고, ai 레포가 이미 pytest-bdd를 씁니다([`bdd-test/python.md`](../.claude/skills/bdd-test/python.md)). `api-tests/`는 pytest라서 같은 도구를 씁니다. 문장과 검증 코드를 따로 두면 어긋나므로 시나리오를 pytest 함수로 번역하지 않았습니다.
- 파일 하나가 한 `.feature`를 `scenarios("../test-cases/<영역>.feature")`로 묶고, 시나리오의 **문장 그대로** 연결 코드를 둡니다. 문장을 바꿔야 하면 원본(`test-cases/`)을 먼저 고칩니다.
- backend가 구현하지 않은 시나리오도 건너뜁니다. backend `.feature` 복사본(`BACKEND_FEATURES_DIR`, 기본 `../backend/src/test/resources/features`)에서 `@todo`가 붙었거나 복사본에 없는 시나리오입니다. 폴더가 없으면 모두 실행합니다.
- `@API` 태그가 없는 시나리오는 건너뜁니다(`conftest.py`). 원본 한 파일에 `@BE`·`@FE` 시나리오가 섞여 있어도 안전합니다.
- 이벤트 저장 결과는 backend에 조회 API가 없어 DB(`behaviorEvent`, `virtualOrder`)를 직접 조회합니다. 소비자는 테스트마다 새로 가입시키고 소비자 ID로 조회하므로 다른 테스트의 이벤트와 섞이지 않습니다.
- backend가 아직 구현하지 않아 실패하는 시나리오는 `conftest.py`의 `KNOWN_BACKEND_GAPS`에 이유와 함께 적어 `xfail(strict)`로 둡니다. 구현되면 XPASS로 실패해 목록에서 지우라고 알려 줍니다. 현재 항목: 같은 `Idempotency-Key`로 주문 재요청(TC-EVT-003, backend ROC-126).
- 의존성: `pytest-bdd`와 pytest 9.2 미만 제한은 [`bdd-test/python.md`](../.claude/skills/bdd-test/python.md)를 따릅니다.
