# 내일의 장 QA

내일의 장 서비스 전체의 품질을 검증하는 QA 레포지토리입니다. 서비스 코드는 없고, 개발 레포(frontend·backend·ai)를 **모두 연결했을 때** 요구사항대로 동작하는지 확인하는 시나리오와 테스트만 둡니다.

## 이 레포의 역할

각 개발 레포는 **내 코드가 맞게 동작하는가**를, 이 레포는 **모든 기능을 붙였을 때 요구사항을 충족하는가**를 확인합니다.

| 레포 | 검증 범위 |
|---|---|
| `frontend` | 컴포넌트·화면 상태 단위 테스트 (Vitest, React Testing Library) |
| `backend` | API·비즈니스 규칙·권한·DB 정합성 테스트 (JUnit, Testcontainers) |
| `ai` | 에이전트 동작·도구 권한·출력 스키마 테스트 (pytest), 품질 평가 (LangSmith 또는 Langfuse) |
| **`qa` (이 레포)** | 서비스 경계를 넘는 검증: 요구사항 추적, API 통합, E2E, 데이터 정확성, 성능, 회귀 |

### 요구사항이 테스트가 되기까지

```
Confluence 요구사항정의서          FR·BR·AC… 번호가 붙은 요구사항
        │
        ▼
docs/rtm.csv                       요구사항 1행 ↔ 검사할 TC ID 연결 ("무엇을 검사하나" 목록)
        │
        ▼
test-cases/*.feature               TC를 사람이 읽는 문장(Gherkin 시나리오)으로 작성. 이 폴더가 원본
        │
        ├──▶ 개발 레포로 복사       태그대로 나눠 복사: @BE → backend, @FE → frontend, @AI → ai
        │      (@todo를 붙여서)      개발자가 구현하면 @todo를 지우고, 각 레포 테스트로 실행한다
        │
        └──▶ 이 레포에서 직접 실행   @API → api-tests/ (통합 테스트)
                                     @E2E → e2e/       (브라우저 E2E)
                                     둘 다 Test env에서 전체 서비스를 띄워 실행한다
```

같은 문장 하나를 여러 곳이 각자의 방법으로 확인합니다. 예를 들어 "전환율은 15%다"는 backend가 계산 로직으로, qa가 서비스를 붙인 상태의 API 응답으로 확인합니다. 작성 규칙은 [테스트 케이스 작성 규칙](test-cases/README.md)에 있습니다.

### 테스트 단계 한눈에

| 단계 | 어디서 | 무엇을 붙여서 | 확인하는 것 | 예 |
|---|---|---|---|---|
| 단위 테스트 | 각 개발 레포 | 자기 코드만 | 함수·API 하나가 맞는지 | backend 전환율 계산 |
| **통합 테스트 (API)** | qa `api-tests/` | postgres + backend + ai | 서버들이 이어져서 **응답·저장 데이터**가 맞는지 | 가입 → 상품 등록 → 승인 → 조회·구매 → 대시보드 15% |
| **E2E** | qa `e2e/` | 위 전부 + frontend | 사용자가 **화면에서** 보는 결과가 맞는지 | 구매 완료 화면에 "실제 지출 0원" |

아래로 갈수록 실제 사용자에 가깝지만 느리고 깨지기 쉬워서, 경계값처럼 경우가 많은 검사는 아래 단계에 두고 E2E에는 대표 흐름만 둡니다.

## 통합 테스트 (API) 과정

브라우저 없이 **서버에 HTTP 요청을 직접 보내고**, 응답과 DB에 저장된 값을 확인합니다. pytest-bdd가 `.feature` 문장을 한 줄씩 읽고, 문장마다 연결된 파이썬 함수(`api-tests/test_<영역>.py`)를 실행합니다.

**예: TC-DASH-004 "고유 조회자 100명 중 15명이 구매하면 전환율은 15%다"** (`test-cases/dashboard.feature` ↔ `api-tests/test_dashboard.py`)

```
시나리오 문장                                  실제로 하는 일
──────────────────────────────────────────    ──────────────────────────────────────────────────────
Given 기업 K의 상품 A가 2026-10-26부터 진열 중이다  기업 가입 → 상품 등록 → 진열 요청 → 운영자 승인 (API), 진열일만 DB로 맞춤
Given 상품 A의 고유 조회자가 100명이고             소비자 100명 가입 → 각자 상세 조회 이벤트 전송 (POST /events)
And 그중 15명이 가상 구매를 했고                   그중 15명이 가상 주문 (POST /virtual-orders)
And 그중 1명은 가상 구매를 3번 했다                 1명이 2번 더 주문 (반복 구매는 전환율에 영향 없어야 함)
When 기업 K가 상품 A의 대시보드를 조회하면          GET /company/products/{id}/metrics
Then 가상 구매 전환율은 15%다                      응답 conversionRate × 100 == 15 확인
```

- 데이터는 **실제 API로** 만듭니다. 가입·등록·승인·구매가 실제 경로를 지나므로 서비스 사이의 연결이 함께 검사됩니다.
- 기대값은 원천 이벤트에서 손으로 다시 계산할 수 있는 숫자로 씁니다(100명 중 15명 = 15%). API에 조회 기능이 없는 저장 결과(예: 이벤트가 몇 건 저장됐나)는 DB를 직접 읽어 확인합니다.
- 파일 구성: `.feature` 하나에 짝 파일 하나(`auth` ↔ `test_auth.py`, `dashboard` ↔ `test_dashboard.py` …), 공용 함수는 `support.py`, 실행 대상 고르기는 `conftest.py`. 자세한 내용은 [`api-tests/README.md`](api-tests/README.md).

## E2E 과정

**진짜 크롬 브라우저**(화면 없이 실행되는 headless)를 띄워 사용자처럼 화면을 클릭하고, 화면에 보이는 결과를 확인합니다. AI가 화면을 보고 판단하는 방식이 아니라, 미리 써 둔 코드가 정해진 순서대로 조작합니다. 그래서 매번 같은 결과가 나오고, 화면이 예상과 다르면 바로 실패합니다. playwright-bdd가 `.feature` 문장마다 연결된 코드(`e2e/steps/*.ts`)를 실행합니다.

**예: TC-SHOP-016 "가상 구매를 완료하면 주문 완료 화면에 실제 지출 0원이 보인다"** (`test-cases/shopping.feature` ↔ `e2e/steps/steps.ts`)

```
시나리오 문장                                  브라우저에서 하는 일
──────────────────────────────────────────    ──────────────────────────────────────────────────────
Given 진열 중인 상품 A의 가격은 3,000원이다        시드 상품 A의 가격 확인
And 소비자 C1이 로그인해 있고                      가입 API로 계정을 만들어 브라우저에 로그인 상태를 넣음
When C1이 상품 A를 2개 바로 구매하면               /shop 열기 → 상품 A 클릭 → [수량 늘리기] → [바로 구매]
                                                → "가상 결제임을 확인했습니다" 체크 → [가상 결제하기]
Then 주문 완료 화면에 실제 지출 0원이 보인다         완료 창의 "실제로 나간 돈" 칸에 "0원"이 보이는지 확인
```

- 소셜 로그인(카카오 등)은 자동화할 수 없어서, 로그인만 API로 하고 이후는 모두 화면에서 조작합니다.
- 버튼·제목은 화면에 보이는 이름으로 찾습니다(`[바로 구매]` 버튼, "장보기" 제목). 이름이 바뀌면 테스트가 실패해서 알려 줍니다.
- 실패하면 그 순간의 스크린샷과 trace(단계별 화면을 되감아 보는 기록)가 남습니다. 자세한 내용은 [`e2e/README.md`](e2e/README.md).

## Test env: 통합 테스트와 E2E를 한 번에 돌리는 곳

GitHub Actions 워크플로 하나가 frontend·backend·ai를 한꺼번에 띄우고 위 두 테스트를 차례로 실행합니다. 각 레포의 테스트가 모두 통과해도 서로 붙였을 때 깨질 수 있어서, 그걸 잡는 곳이 여기입니다.

```
① 코드 가져오기   frontend · backend · ai · infra  (입력한 브랜치, 기본 develop)
       │
② 띄우기          postgres + backend + ai + frontend(nginx) → 헬스체크 → test-data/seed.sql 적재
       │
③ 통합 테스트      pytest      → @API 시나리오 + 기본 점검(test_smoke.py)
       │
④ E2E             Playwright  → @E2E 시나리오  (③이 실패해도 ④는 돈다)
       │
⑤ 정리            실행 요약에 테스트한 커밋 SHA. 실패하면 Playwright 리포트·스크린샷·서비스 로그를 남김
```

매번 GitHub이 빌려주는 임시 리눅스 컴퓨터에서 빈 DB로 새로 띄우고, 끝나면 모두 사라집니다.

### 언제, 어떻게 돌리나

- **언제**: 시연·배포 전, 여러 레포의 PR이 병합된 뒤, 아직 병합하지 않은 PR을 미리 합쳐 보고 싶을 때
- **어떻게**: qa 레포 → **Actions** → 왼쪽 **Test env** → **Run workflow** → 초록 **Run workflow**. 목록 맨 위 실행을 누르면 진행 상황이 보입니다(약 5분).

| 입력칸 | 뜻 (기본값 `develop`) |
|---|---|
| Use workflow from | qa의 어느 브랜치에 있는 테스트를 쓸지 |
| frontend · backend · ai | 각 레포의 어느 코드를 띄워 검사할지. PR을 미리 확인하려면 그 브랜치 이름 |
| infra | 서비스를 띄우는 Dockerfile을 어디서 가져올지 |
| performance | 켜면 성능 TC 2개(이벤트 수집률·대시보드 표시 시간)도 잰다. 몇 분 더 걸린다 |

터미널에서는 `gh workflow run test-env.yml`(PR 브랜치는 `-f backend_ref=feat/ROC-123`처럼 지정)로 실행합니다.

### 결과 읽기

| 결과 | 뜻 |
|---|---|
| **passed** | 통과 |
| **failed** | 붙였을 때 깨짐. `API tests` 단계의 `FAILED` 줄, E2E는 artifact `playwright-report`, 서버 원인은 `Service logs on failure` 단계를 본다 |
| **skipped** | 아직 실행할 때가 아님. 대부분 개발 레포가 아직 구현하지 않은 시나리오(복사본에 `@todo`)이거나, 같은 `.feature`에 섞인 다른 계층용 시나리오다. 이유별 개수는 `API tests` 단계 로그 맨 아래에 나온다 |

개발 레포가 `@todo`를 지우는 순간 그 시나리오가 자동으로 실행 대상이 됩니다. 그래서 **skipped가 줄고 passed가 느는 것이 곧 진척**입니다. 개발은 끝났는데 qa 연결 코드가 없으면 failed로 알려 줍니다.

실행 요약에는 TC별 표 아래에 **레포별·연결점별 지표**(infra·backend·frontend·AI와 그 사이 응답 시간·오류·자원)와 비기능 요구사항 12개 현황도 붙습니다. 지표와 기준은 [performance/README.md](performance/README.md#레포별연결점별-지표)에 있습니다.

### 필요한 것

- qa 레포 Secret `APP_REPOS_TOKEN`: 비공개 레포 4개(frontend·backend·ai·infra)를 읽는 fine-grained 토큰(Contents Read-only). **만료되면 ① 단계에서 실패**하니 새로 발급해 바꿉니다.
- 다른 Secret은 없습니다. DB 비밀번호 등은 이 임시 환경 전용 더미 값이고, LLM 키는 일부러 넣지 않습니다.

로컬에서 띄우는 법, 테스트 데이터, 외부 서비스를 막는 방법은 [테스트 환경 문서](docs/test-env.md)에 있습니다.

## 구조

```
qa/
├── docs/            # 프로젝트 파악, 테스트 계획, RTM, 요구사항 리뷰, 품질 보고서
├── test-cases/      # 기능 영역별 테스트 케이스 원본 (Gherkin .feature)
├── api-tests/       # 서비스 간 API 통합 테스트 (pytest-bdd)
├── e2e/             # 사용자 흐름 E2E 테스트 (Playwright + playwright-bdd)
├── postman/         # 탐색·수동 API 테스트용 Postman 컬렉션
├── performance/     # 부하 테스트 (JMeter)
├── test-data/       # 테스트 데이터·시나리오 fixture (seed.sql)
├── scripts/         # 테스트 환경 띄우기·내리기
├── docker-compose.test.yml          # Test env 서비스 구성(postgres·ai·backend·frontend)
└── .github/workflows/test-env.yml   # Test env 실행 워크플로
```

## 문서

- [프로젝트 파악 메모](docs/project-context.md): 받은 설계 문서 10개를 QA 관점으로 정리
- [테스트 계획](docs/test-plan.md): 레포별 책임, 브랜치 단계별 검증, 팀 합의 안건
- [테스트 환경](docs/test-env.md): `scripts/test-env.sh up`으로 서비스를 띄우고 테스트 데이터를 넣는 방법
- [RTM](docs/rtm.csv): 요구사항과 테스트 케이스 연결
- [테스트 케이스 작성 규칙](test-cases/README.md)

## 진행 상태

- [x] 프로젝트 문서 파악
- [x] 레포 기본 구조
- [x] 요구사항 기준 확정: 최신 결정 채택 (`docs/project-context.md` 11장)
- [x] 결정반영본 원문으로 요구사항 번호 전체 대조 (Confluence 요구사항정의서)
- [x] 개발 레포 4개에 CLAUDE.md·PR 템플릿 초안, `develop` 브랜치 생성
- [x] RTM 초안 (Must 범위, 96행 · TC 109개 배정)
- [ ] P0 테스트 케이스 작성
- [x] E2E·API 테스트 환경 구성과 CI 연결 (Test env, 수동 실행)
- [ ] Test env 정기 실행(`schedule`)
