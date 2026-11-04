# 내일의 장 QA

내일의 장 서비스 전체의 품질을 검증하는 QA 레포지토리입니다.

## 역할 분담

| 레포 | 검증 범위 |
|---|---|
| `frontend` | 컴포넌트·화면 상태 단위 테스트 (Vitest, React Testing Library) |
| `backend` | API·비즈니스 규칙·권한·DB 정합성 테스트 (JUnit, Testcontainers) |
| `ai` | 에이전트 동작·도구 권한·출력 스키마 테스트 (pytest), 품질 평가 (LangSmith 또는 Langfuse) |
| **`qa` (이 레포)** | 서비스 경계를 넘는 검증: 요구사항 추적, API 통합, E2E, 데이터 정확성, 성능, 회귀 |

각 개발 레포는 **내 코드가 올바르게 동작하는가**를, 이 레포는 **모든 기능이 연결됐을 때 요구사항을 충족하는가**를 확인합니다.

## Test env: 전체 서비스를 붙여서 한 번에 검사하기

버튼 한 번으로 frontend·backend·ai 코드를 **한꺼번에 띄우고**, 이 레포의 시나리오로 **통합 테스트(API)와 E2E(브라우저)**를 돌립니다. 각 레포 단위 테스트가 모두 통과해도 서로 붙였을 때 깨질 수 있어서, 그걸 잡는 곳이 여기입니다.

### 언제 돌리나

- 시연·배포 전
- 여러 레포의 PR이 병합된 뒤(서로 맞물려 깨지지 않았는지)
- 아직 병합하지 않은 PR을 미리 합쳐 확인하고 싶을 때(아래 입력칸에 그 브랜치를 넣는다)

### 돌리는 법

1. qa 레포 → **Actions** → 왼쪽 **Test env**
2. 오른쪽 **Run workflow**
3. 칸은 그대로 두면 모두 `develop`

   | 칸 | 뜻 |
   |---|---|
   | Use workflow from | qa의 어느 브랜치에 있는 테스트를 쓸지 |
   | frontend · backend · ai 브랜치 | 각 레포의 어느 코드를 띄워 검사할지 (브랜치·태그·커밋) |
   | infra 브랜치 | 서비스를 띄우는 Dockerfile을 어디서 가져올지 |

4. 초록 **Run workflow** → 목록 맨 위에 생긴 실행을 누르면 진행 상황이 보인다(약 5분)

터미널에서는 `gh workflow run test-env.yml` 한 줄로 실행합니다. PR 브랜치를 넣을 때는 `-f backend_ref=feat/ROC-123`처럼 씁니다(`frontend_ref`·`ai_ref`·`infra_ref`도 같음).

### 안에서 일어나는 일

```
① 코드 가져오기   frontend · backend · ai · infra  (입력한 브랜치, 기본 develop)
       │
② 띄우기          postgres + backend + ai + frontend(nginx) → 헬스체크 → test-data/seed.sql 적재
       │
③ API 테스트      pytest      @API 시나리오   브라우저 없이 서버에 직접 요청       = 통합 테스트
       │
④ E2E 테스트      Playwright  @E2E 시나리오   화면 없는 크롬으로 실제 클릭·확인    = E2E
       │          (③이 실패해도 ④는 돈다)
⑤ 정리            실행 요약에 테스트한 커밋 SHA. 실패하면 Playwright 리포트·스크린샷·서비스 로그를 남김
```

매번 GitHub이 빌려주는 임시 리눅스 컴퓨터에서 새로 띄우고, 끝나면 모두 사라집니다. DB도 매번 비어 있는 상태에서 시작합니다.

### 어떤 시나리오가 도나

따로 만든 실행용 시나리오는 없습니다. `test-cases/*.feature` 원본을 **태그로 골라서** 실행합니다.

| 태그 | 실행기 | 연결 코드 |
|---|---|---|
| `@API` | pytest (`api-tests/`) | `.feature` 파일마다 짝 파일 하나: `auth` ↔ `test_auth.py`, `dashboard` ↔ `test_dashboard.py`, `event`, `flow`, `product-register`, `shopping`도 같은 식 |
| `@E2E` | Playwright (`e2e/`) | `e2e/steps/*.ts` |
| (태그 없음) | pytest | `test_smoke.py`: 서버가 떴는지·로그인되는지만 보는 기본 점검 6개 |

`ai-insight.feature`의 `@API` 시나리오는 backend 인사이트 API가 생기면 연결합니다.

### 결과 읽는 법

| 결과 | 뜻 | 할 일 |
|---|---|---|
| **passed** | 통과 | 없음 |
| **failed** | 붙였을 때 깨짐 | `API tests` 단계 로그의 `FAILED` 줄, E2E는 실행 페이지 아래 artifact `playwright-report`(실패 순간 스크린샷·trace), 서비스 쪽 원인은 `Service logs on failure` 단계 |
| **skipped** | 아직 실행할 때가 아님 | 아래 이유별로 확인 |

API skip 이유는 `API tests` 단계 로그 맨 아래 `short test summary info`에 이유별 개수로 찍힙니다(`SKIPPED [25] … @API 태그가 없는 시나리오…`). E2E skip은 모두 frontend 쪽 이유입니다.

| skip 이유 | 뜻 | 언제 풀리나 |
|---|---|---|
| `@API 태그가 없는 시나리오(다른 계층에서 실행)` | 같은 `.feature`에 섞인 화면·backend 자체 테스트용 시나리오 | 풀릴 일 없음. 그 레포에서 실행되니 정상 |
| `backend 미구현(@todo)` · `backend 복사본에 아직 없음` | backend가 아직 만들지 않음 | backend가 복사본에서 `@todo`를 지우면 **자동으로** 실행 |
| `frontend 복사본에 @todo가 있는 시나리오` 등 (E2E) | 화면이 아직 없음 | frontend가 `@todo`를 지우면 자동으로 실행 |
| `qa 전용 시나리오, …` | qa가 이어 붙일 기능이 아직 없음(`api-tests/conftest.py`의 `QA_PENDING`) | 기능이 생기면 qa가 연결 코드를 쓰고 목록에서 뺀다 |
| `… 실제 오늘이 … 이후일 때만 실행한다` | 날짜를 전제로 한 시나리오. 서버 시계를 바꿀 수 없음 | 그 날짜가 지나면 자동으로 실행 |

개발 레포가 `@todo`를 지우는 순간 시나리오가 실행 대상이 되므로, **skipped가 줄고 passed가 느는 것이 곧 진척**입니다. 개발은 끝났는데 qa 연결 코드가 없으면 skip이 아니라 failed가 되어 빠진 것을 알려 줍니다.

### 필요한 것

- qa 레포 Secret `APP_REPOS_TOKEN`: 비공개 레포 4개(frontend·backend·ai·infra)를 읽는 fine-grained 토큰, 권한은 Contents Read-only. **만료되면 ① 단계에서 실패**하니 새로 발급해 Secret을 바꿉니다.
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
