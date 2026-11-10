# 테스트 계획

> 상태: **초안**. 팀 합의가 필요한 항목은 [10. 팀 합의 안건](#10-팀-합의-안건)에 모았습니다. 합의 후 이 문서를 갱신합니다.

## 1. 목적

내일의 장의 품질을 검증하는 방식, 레포별 테스트 책임, 브랜치 단계별 검증 시점을 정의합니다.

서비스의 가치는 수집 데이터 분석에 있으므로, 테스트는 **이벤트 수집·집계 정확성, 권한 분리, AI 결과 검증**을 가장 우선합니다. 우선순위 기준은 [`test-cases/README.md`](../test-cases/README.md)를 따릅니다.

## 2. 레포별 검증 범위

| 레포 | 무엇을 확인하나 | 테스트 위치 (예시) | 실행 명령 (예시) |
|---|---|---|---|
| `backend` | API, 비즈니스 규칙, 권한, DB 정합성 | `src/test/java/...` | `./gradlew test` |
| `frontend` | 컴포넌트, 입력 검증, 화면 상태 | `src/**/*.test.tsx` | `npm test` |
| `ai` | 에이전트 동작, 도구 권한, 출력 스키마, 수치 검증 | `tests/test_*.py` | `pytest` |
| `infra` | 이미지 빌드, 컨테이너 기동, 헬스체크 | 배포 스크립트·워크플로 | 레포 결정 후 확정 |
| **`qa`** | 레포들이 **연결된 상태**에서 요구사항 충족 여부 | `e2e/`, `api-tests/` | 환경 구성 후 확정 |

- 각 개발 레포는 **자기 코드가 올바르게 동작하는가**를 확인합니다.
- `qa` 레포는 **무엇을 확인할지 정하고, 조립된 서비스가 요구사항대로 동작하는가**를 확인합니다.
- `.github/workflows/`에는 테스트 코드가 아니라 **테스트를 언제·어떻게 실행할지**를 적은 CI 설정만 둡니다.

### 예: 전환율 15%

| 계층 | 확인 내용 | 위치 |
|---|---|---|
| BE 단위 | 계산 함수가 고유 구매자 ÷ 고유 조회자로 15%를 반환 | `backend` |
| FE 단위 | 15%를 받으면 화면에 올바르게 표시 | `frontend` |
| E2E | 소비자 100명 조회, 15명 구매(1명은 3번 구매) 후 대시보드에 실제로 15% 표시 | `qa` |

단위 테스트만으로는 마지막 줄을 확인할 수 없습니다. 이 빈틈을 `qa` 레포가 맡습니다.

## 3. 역할과 책임

### 기본 원칙

- **단위 테스트는 기능을 만든 개발자가 같은 PR에 함께 작성합니다.** 코드 구조를 가장 잘 알고, 기능과 테스트가 함께 올라와야 CI가 그 PR을 검증할 수 있기 때문입니다.
- **QA는 무엇을 테스트해야 하는지 정하고, 제대로 테스트됐는지 확인합니다.**

### 단계별 역할

| 단계 | QA (박태정) | 개발 담당자 |
|---|---|---|
| 개발 전 | 테스트 케이스(`.feature`)로 필수 확인 항목 정리, 각 레포에 `@todo`로 복사 | `@todo` 시나리오를 보고 구현 범위 파악 |
| 개발 중 | 기대 결과가 애매하면 기준 결정 | 기능 코드와 단위 테스트 작성 |
| PR 리뷰 | 필수 TC가 테스트에 빠지지 않았는지 확인 | 리뷰 반영 |
| develop 병합 후 | 통합·E2E 테스트 실행, 버그를 Jira에 등록 | 버그 수정과 재발 방지 테스트 추가 |

### QA가 개발 레포에 직접 테스트를 쓰는 경우

- **P0 핵심 규칙:** 전환율 계산, 이벤트 중복 방지, 타 기업 데이터 차단. Testcontainers로 실제 PostgreSQL을 띄우는 통합 테스트를 QA가 작성해 이중으로 확인할 수 있습니다.
- **버그 재현 테스트:** QA가 찾은 버그를 실패하는 테스트로 재현해 넘기면, 개발자는 그 테스트가 통과하도록 수정합니다.

직접 작성하더라도 PR로 올리고 해당 레포 담당자의 리뷰를 받습니다.

## 4. 테스트 요구사항 전달 방식

TC는 Gherkin `.feature`로 쓰고, 개발 레포는 Cucumber 계열 실행기로 그대로 실행합니다([ADR-024](https://rocket-boyzz.atlassian.net/wiki/spaces/VZCMZ/pages/6094850/ADR+2026-10-29)). 작성 규칙은 [`test-cases/README.md`](../test-cases/README.md)에 있습니다.

### 원본과 배포본

| 위치 | 내용 | 읽는 사람 |
|---|---|---|
| `qa` 레포 `test-cases/*.feature`, `docs/rtm.csv` | **원본.** 전체 TC, 요구사항 연결, 통합·E2E TC 포함. `@todo` 없음 | QA |
| 각 개발 레포 `.feature` 폴더 | **배포본.** 그 레포 계층 태그가 붙은 시나리오만, 문장 그대로 + `@todo` | 팀원, Claude |

| 레포 | 실행기 | `.feature` 위치 (제안) |
|---|---|---|
| backend | Cucumber-JVM (`cucumber-java`·`cucumber-spring`·`cucumber-junit-platform-engine`) | `src/test/resources/features/` |
| ai | pytest-bdd | `tests/features/` |
| frontend | `@amiceli/vitest-cucumber` | `src/features/` |
| qa `api-tests/` | pytest-bdd | 복사하지 않고 `test-cases/` 원본을 그대로 읽는다. `@API` 시나리오만 실행 |

- `qa` 레포는 QA 전용 비공개 레포라서 다른 팀원의 Claude가 읽을 수 없습니다. Claude가 참고하려면 파일이 해당 레포 안에 있어야 합니다.
- 전체를 복사하지 않습니다. 범위 밖 시나리오가 있으면 Claude가 엉뚱한 범위까지 구현하려 하고, 원본과 내용이 어긋나기 쉽습니다.
- TC를 바꾸면 원본을 먼저 고치고, 해당 레포의 배포본을 PR로 갱신합니다.

### `@todo`로 시작하는 TDD

```
① QA: 개발 레포에 .feature를 @todo와 함께 PR → CI는 @todo를 건너뛰어 통과 → 병합
② 개발자·에이전트: 맡은 TC의 @todo 삭제 → 실행해서 실패 확인(red)
③ 연결 코드(step definition)와 구현 → 통과(green) → 정리
④ PR = @todo 삭제 + 연결 코드 + 구현. QA가 리뷰에서 문장 변경·@todo 재부착을 확인
```

- `@todo`는 QA가 처음 넣을 때만 붙입니다. 한 번 지운 `@todo`를 다시 붙이지 않습니다.
- RTM `status`: 원본에 시나리오가 있으면 `작성`, 해당 레포에서 `@todo`가 빠지고 CI가 통과하면 `통과`.

### 각 레포 에이전트 지침

각 레포 `.claude/skills/bdd-test/`(원본: 이 레포 `.claude/skills/bdd-test/`)에 규칙을 두고 implementer·reviewer 에이전트에 연결합니다. ai 레포는 ROC-147로 적용했고, backend·frontend는 ROC-148·149에서 적용합니다.

- implementer: `@todo` 삭제 → red 확인 → 연결 코드·구현 → green 순서로 구현하고 red·green 결과를 보고합니다.
- reviewer: `.feature` 문장 변경, `@todo` 재부착, red 기록을 확인합니다.
- 담당자는 `/bdd-test check`로 자기 레포 테스트가 규칙을 지키는지 점검합니다(코드는 고치지 않고 목록만 보고).

- 배포본과 스킬 추가는 **QA가 각 레포에 PR로 직접 올립니다.** 팀원은 리뷰·승인만 합니다.
- 스킬은 Claude가 따르려고 하는 안내일 뿐 강제 장치가 아닙니다. 실제로 지켜졌는지는 PR 리뷰에서 확인합니다.

## 5. CI와 PR 리뷰

CI와 리뷰는 서로 다른 것을 확인하므로 둘 다 필요합니다.

| | CI (자동) | PR 리뷰 (사람) |
|---|---|---|
| 확인하는 것 | 작성된 테스트가 **통과하는가** | 필요한 테스트가 **작성됐는가** |
| 한계 | 테스트가 빠졌는지 모름. 테스트가 0개여도 통과 | 매번 직접 실행해 볼 수 없음 |

### CI

- 각 레포 `.github/workflows/ci.yml`에서 PR 생성·업데이트 시 빌드와 테스트를 실행합니다.
- 설정은 DevOps 담당(문주현)과 함께 만들고, **PR마다 어떤 검사를 필수로 돌릴지는 QA가 정합니다.**
- PoC(`Rocket-Boyzz/PoC`)에서 Playwright + GitHub Actions 구성을 검증했습니다.

### PR 리뷰

각 레포의 `.github/pull_request_template.md`에 다음 항목을 넣어 리뷰 시 누락을 확인합니다.

```markdown
## 관련 Jira
NJD-00

## 관련 TC
- TC-EVT-001

## 테스트
- [ ] 관련 TC를 테스트로 추가했다
- [ ] 로컬에서 테스트가 통과했다
```

### 병합 차단 제약

비공개 레포 + GitHub Free 플랜에서는 Rulesets와 Branch Protection을 쓸 수 없어 **CI 실패 시 병합 차단을 강제할 수 없습니다.** PoC 레포에서 API로 확인했습니다. 선택지:

1. 레포를 public으로 전환
2. GitHub Team 플랜으로 업그레이드
3. 팀 규칙으로 운영: **CI가 실패한 PR은 병합하지 않는다**

## 6. 브랜치 단계별 검증 (git flow)

git flow와 `develop` 브랜치 운영은 팀 합의를 마쳤습니다.

```
feature/*  ──PR──▶  develop  ──▶  release/*  ──▶  main
   │                  │              │              │
 단위 테스트(CI)   통합·E2E 테스트   회귀 테스트      운영 배포
 + 코드 리뷰       (QA 주력 구간)   (출시 전 최종)   (검증 완료 상태)
```

| 시점 | QA가 하는 일 | 실행 위치 |
|---|---|---|
| feature → develop PR | CI로 단위 테스트 통과 확인, 리뷰에서 필수 TC 누락 확인 | 각 개발 레포 CI |
| **develop 병합 후** | 여러 레포의 develop을 함께 띄운 테스트 환경에서 API·E2E 테스트 실행, 버그를 Jira에 등록 | `qa` 레포 |
| release 브랜치 | 회귀 테스트 전체 실행, 품질 보고서로 출시 여부 판단 | `qa` 레포 |
| main 병합 | 배포 후 기본 동작 확인(Smoke Test) | `qa` 레포 또는 `infra` |

- QA의 주 무대는 **develop**입니다. main에서 버그가 발견되면 QA 단계에서 놓친 것입니다.
- 실패를 재현할 수 있도록, 테스트 환경에 배포된 각 레포의 커밋 SHA 또는 이미지 태그를 기록합니다.
- JMeter 부하 테스트와 실제 LLM을 호출하는 AI 평가는 비용과 시간 때문에 매 PR이 아니라 release 단계나 주요 변경 시 실행합니다.
- 실제 LLM을 부르는 AI 평가 예산은 **평가 전용 총 20달러**입니다([ADR-062](https://rocket-boyzz.atlassian.net/wiki/spaces/VZCMZ/pages/14581762), 2026-11-10 확정). dev·운영 서비스 비용은 포함하지 않습니다.
  - 실행: ai 저장소 `evals/`(인사이트 평가·반복 실행·등록 경로 평가). 키는 로컬 `ai/.env`를 셸로만 읽고, 실행 한 번의 상한은 `--max-cost`(기본 2달러, 시작 차단)입니다.
  - 누적 사용액: ai `docs/eval/` 결과 문서에 적힌 비용의 합으로 관리하고 OpenAI 대시보드 청구액과 가끔 대조합니다. 2026-11-10까지 약 0.20달러(인사이트 LLM 호출 1번 약 0.0009달러).

## 7. QA 테스트 실행 흐름

### QA 테스트는 실행 중인 서비스를 검사합니다

| | 개발 레포 단위 테스트 | `qa` 레포 테스트 |
|---|---|---|
| 검사 대상 | 그 레포의 소스 코드 | **실제로 띄운 서비스** (backend + ai + DB + frontend) |
| 필요한 것 | 소스 코드 | 서비스가 모두 실행 중인 환경 |
| 비유 | 부품을 공장에서 검사 | 완성된 차를 도로에서 주행 |

`qa` 레포에는 서비스 소스 코드가 없습니다. "서비스에 이런 요청을 보내면 이런 결과가 나와야 한다"는 테스트만 둡니다.

### 예: backend에 이벤트 저장 기능이 병합됐을 때

```
① backend 레포
   feature/event-collect → develop PR
   └─ backend CI: 단위 테스트 통과 → 병합

② 이미지 준비 (ROC-72에서 변경: 이미지를 미리 올리지 않는다)
   qa 워크플로가 backend·ai·infra 소스(develop 또는 지정한 ref)를 받아
   └─ infra의 Dockerfile로 직접 빌드. 테스트한 커밋 SHA를 실행 요약에 남긴다 (docs/test-env.md)

③ qa 레포
   1. 서비스 띄우기 (8장)
   2. 헬스체크로 모든 서비스 준비 확인
   3. 테스트 데이터 넣기 (test-data/)
   4. API 테스트 실행 (api-tests/, pytest)
      예: 같은 이벤트 ID 두 번 전송 → 1건만 저장되는가
   5. E2E 테스트 실행 (e2e/, Playwright)
      예: 소비자 100명 조회·15명 구매 → 대시보드에 15%가 보이는가
   6. 결과 리포트와 테스트한 이미지 태그 기록

④ 결과
   통과 → 끝
   실패 → QA가 리포트 확인·재현 → Jira 버그 등록
        → 해당 개발 레포에서 수정 PR (재발 방지 테스트 포함)
        → 병합되면 ②부터 다시
```

**버그 수정은 `qa` 레포가 아니라 해당 개발 레포에서 합니다.** `qa` 레포는 문제를 찾고 알리는 역할입니다.

### ③을 시작하는 방법

| 방법 | 동작 | 비고 |
|---|---|---|
| 수동 실행 | Actions 탭에서 직접 실행 (`workflow_dispatch`) | 처음 시작할 때 |
| 정기 실행 | 매일 밤 1회 자동 실행 (`schedule`) | 문제를 다음 날 알게 됨 |
| 병합 시 자동 실행 | 개발 레포 워크플로가 병합 후 `qa` 레포에 실행 신호 전송 (`repository_dispatch`) | 가장 빠름. 레포 간 신호용 토큰 필요 |

**수동 → 정기 → 병합 시 자동** 순서로 늘립니다. 비공개 레포는 Actions 사용 시간이 월 2,000분이라 처음부터 병합마다 실행하면 금방 소진됩니다.

### `qa` 레포 안에서 일어나는 작업

| 종류 | 예 | PR에서 일어나는 일 |
|---|---|---|
| 문서 | 테스트 케이스, RTM, 테스트 계획 | 리뷰 후 병합. 실행할 것이 없음 |
| 테스트 코드 | `api-tests/test_event_dedup.py` 추가 | CI가 새 테스트를 현재 develop 환경에 실제로 실행해 **테스트 코드 자체가 맞는지** 확인. 테스트가 틀리면 멀쩡한 서비스를 버그로 오해함 |

## 8. 테스트 환경 구성

### 개념

- **Docker 이미지**: 서비스 실행에 필요한 런타임·코드·설정을 담은 상자. 어느 컴퓨터에서든 같은 방식으로 실행됩니다.
- **docker compose**: 이미지 여러 개를 어떤 순서로, 어떻게 연결해서 켤지 적은 설정 파일입니다.

| 이미지 | 내용 |
|---|---|
| backend | Java + Spring Boot 앱 + 설정 |
| ai | Python + FastAPI 앱 + 설정 |
| postgres | PostgreSQL 17 공식 이미지 |
| frontend | 빌드된 React 파일 + 웹 서버 |

### 방식: CI에서 매번 띄우기

GitHub Actions가 빌려주는 임시 컴퓨터에서 서비스 전체를 띄우고, 테스트가 끝나면 컴퓨터째로 지웁니다.

```
GitHub Actions 임시 컴퓨터(Ubuntu) 1대
   ├─ 1. qa 레포 받기 (테스트 코드, compose 파일)
   ├─ 2. backend·ai·infra 소스 받기 (비공개 레포, 읽기 토큰)
   ├─ 3. docker compose up --build → 이미지 빌드 후 실행 (현재 db·ai·backend, frontend는 ROC-73)
   │      localhost:8080 (backend), localhost:8000 (ai)
   ├─ 4. 헬스체크 통과까지 대기
   ├─ 5. pytest → localhost:8080, Playwright → localhost:3000
   ├─ 6. 결과 리포트 저장
   └─ 7. 종료 → 임시 컴퓨터 삭제
```

- 매번 새 환경에서 시작하므로 테스트끼리 데이터가 섞이지 않습니다.
- PoC의 `playwright.config.cjs` `webServer`가 `index.html` 하나를 띄운 방식을 서비스 4개로 넓힌 것입니다.

### compose 파일 (`docker-compose.test.yml`)

실제 파일은 레포 루트의 [`docker-compose.test.yml`](../docker-compose.test.yml)이고, 띄우는 방법은 [`test-env.md`](test-env.md)입니다. 처음 이 문서에 둔 예시와 달라진 점:

| 예시 | 실제 | 이유 |
|---|---|---|
| `ghcr.io/rocket-boyzz/*:develop` 이미지 | infra의 Dockerfile로 소스에서 `build` | 이미지는 ECR에 올라가고 qa가 받을 권한이 없다. 소스 빌드로 ref를 골라 테스트할 수 있다 |
| ai `LLM_MODE: mock` | 같음. `OPENAI_API_KEY`는 넘기지 않음 | ai ROC-243으로 mock 스위치가 생겼다(2026-11-09) |
| `AI_URL: http://ai:8000` | `AI_BASE_URL: http://ai:8000` | backend의 실제 환경변수 이름(ROC-234) |
| frontend `3000:80` | 넣지 않음 | frontend 이미지 빌드 방법이 없다. ROC-73에서 추가 |

### 외부 서비스는 가짜(mock)로 바꿉니다

실제 LLM·네이버 API를 매번 부르면 비용이 들고, 결과가 매번 달라 테스트가 불안정해지며, 외부 장애에 테스트가 실패합니다.

| 대상 | 평소 테스트 | 실제 호출 시점 |
|---|---|---|
| LLM | 정해진 답을 돌려주는 가짜 | release 전 AI 품질 평가 (NFR-004, NFR-005) |
| 네이버 API | 저장해 둔 응답을 돌려주는 가짜 | 연동 확인할 때만 |

ai 서버는 `LLM_MODE=mock`으로 LLM 대신 입력을 그대로 인용한 고정 형식 응답을 씁니다(ai ROC-243, 2026-11-09). 네이버 API는 호출 주체가 backend(ADR-025)인데 backend에는 아직 가짜 스위치가 없어, 키를 넣지 않아 실제 호출을 막습니다. 이때 네이버 결과 항목은 모두 failed로 갑니다(`test-env.md`).

### 다른 방식과 비교

| | CI에서 매번 띄우기 (채택) | 공용 개발 서버 |
|---|---|---|
| 준비 | compose 파일 하나 | 서버 운영, 배포 자동화 |
| 비용 | Actions 사용 시간 | 서버 비용이 계속 발생 |
| 데이터 | 매번 깨끗함 | 팀원이 쓰던 데이터가 섞임 |
| 시작 시간 | 매번 1-3분 | 바로 가능 |
| 팀원 화면 확인 | 불가 | 가능 |

6주 일정에서는 매번 띄우기로 시작하고, 팀원이 화면을 함께 봐야 할 때 공용 개발 서버를 추가합니다.

### 레포별 준비 사항

| 담당 | 할 일 |
|---|---|
| backend, ai, frontend 개발자 | `Dockerfile` 작성 |
| infra | Dockerfile(`docker/`)과 dev 배포용 ECR 이미지(ROC-140). qa는 이 Dockerfile로 직접 빌드하므로 개발 레포 CI가 이미지를 올릴 필요는 없다 |
| backend, ai 개발자 | 헬스체크 주소 (예: `/health`) |
| ai 개발자 | LLM·네이버 API를 가짜로 바꾸는 설정 스위치 |
| infra 담당 + QA | `docker-compose.test.yml` 작성 |
| QA | `qa` 레포 워크플로: compose 실행 → 테스트 → 정리 |

- **테스트 전용 compose는 `qa` 레포**에, 운영 배포 설정은 `infra` 레포에 둡니다.

### 지금 할 수 있는 것

개발 레포가 아직 비어 있어 ②·③은 서비스가 생긴 뒤에 진행합니다.

1. **지금:** P0 테스트 케이스(`.feature`) 작성, 각 레포에 `@todo`로 복사
2. **서비스가 생기면:** infra 담당과 함께 `docker-compose.test.yml` 작성
3. **그다음:** 첫 API 테스트를 넣고 수동 실행으로 확인

## 9. 흐름 요약

```
요구사항 정의서
   ↓ 확인 항목 추출
docs/rtm.csv          무엇을 확인할지
   ↓
test-cases/*.feature  어떻게 확인할지 (Gherkin)
   ↓ 레포별로 나눠 배포
각 레포 .feature      @todo로 복사, 개발자와 Claude가 TDD로 구현
   ↓ 자동화
   ├─ 각 개발 레포 .feature·단위 테스트 ← 개발자 작성, PR CI에서 실행
   └─ qa 레포 e2e/, api-tests/  ← QA 작성, develop 병합 후 실행
   ↓
실패 → Jira 버그 등록 → 수정 PR에 재발 방지 테스트 추가
```

## 10. 팀 합의 안건

### 합의 완료
- [x] git flow 사용, `develop` 브랜치 운영 (`backend`, `frontend`, `ai`, `infra`에 `develop` 생성 완료)
- [x] 기본 브랜치는 `develop`으로 한다 (`backend`, `frontend`, `ai`, `infra`)
- [x] 요구사항 기준은 최신 결정으로 한다 ([`project-context.md` 11장](project-context.md#11-요구사항-기준-최신-결정-채택-))

### 테스트·리뷰
- [ ] 단위 테스트는 기능을 만든 사람이 같은 PR에 함께 올린다
- [ ] QA는 각 레포에 `.feature`를 `@todo`로 복사해 필수 항목을 공유하고, PR 리뷰에서 누락을 확인한다 (ADR-024, 제안)
- [ ] P0 규칙의 통합 테스트는 QA가 작성할 수 있고, 해당 레포 담당자가 리뷰한다
- [ ] 각 레포 CLAUDE.md 테스트 규칙 확정 (초안 반영 완료, 합의 후 "초안" 표시 제거)
- [ ] PR 템플릿 확정 (초안 반영 완료, 합의 후 "초안" 표시 제거)
- [ ] 병합 차단 방식: public 전환 / 유료 플랜 / 팀 규칙 중 선택
- [ ] develop 통합 테스트 환경 구성 방식과 담당 (Infra 담당과 논의)

### 저장소 설정
- [x] 4개 레포 기본 브랜치를 `develop`으로 변경 (설정 완료)
- [ ] 레포별 빌드 도구 확정 (Gradle/Maven, npm/pnpm, pip/uv/poetry) 후 CLAUDE.md·PR 템플릿의 예시 명령 수정

### 테스트 환경
- [x] 각 서비스 `Dockerfile`: infra 레포에 있다(ROC-140). GHCR 업로드 대신 qa가 소스에서 빌드하기로 했다(ROC-72, `test-env.md`)
- [x] backend·ai 헬스체크 주소: backend `/actuator/health`, ai `/health`
- [x] ai LLM 가짜 모드 스위치 `LLM_MODE=mock` (ai ROC-243, 2026-11-09)
- [ ] backend 네이버 API 가짜 모드 스위치 (지금은 키를 넣지 않아 항목이 모두 failed로 감)
- [x] `docker-compose.test.yml` 작성 (`qa` 레포, ROC-72). Actions 첫 실행으로 확인 전
- [ ] `qa` 테스트 실행 방식 단계 (수동 → 정기 → 병합 시 자동)

### Jira
- [ ] 새 Jira 프로젝트 생성 여부와 시점 (현재 프로젝트는 연습용)
- [ ] 프로젝트 키 (예: `NJD`)
- [ ] 이슈 유형: Epic, Story, Task, Bug, Subtask 중 사용할 것
- [ ] 상태 흐름 (예: 할 일 → 진행 중 → 리뷰 → QA → 완료)
- [ ] 초기 Epic 구성 (예: 소비자 서비스, 기업 상품 등록, 대시보드·AI 인사이트, 데이터·인프라, QA·품질 자동화)
- [ ] GitHub for Atlassian 연동 여부
- [ ] 브랜치·커밋·PR 이름에 이슈 키 넣는 규칙 (예: `feature/NJD-12-event-collect`, `NJD-12 feat: ...`)
- [ ] PoC 레포의 Jira ↔ GitHub Issue 양방향 동기화(`jira-poll.yml`, `jira-sync.yml`) 유지 또는 제거. 5분마다 실행되어 Actions 사용 시간을 크게 소모함
- [ ] 버그 티켓 필수 항목: 재현 절차, 기대 결과, 실제 결과, 심각도, 증거, 실행 환경

### Jira 확정 전 임시 운영
- 브랜치·커밋에 이슈 키 없이 작업한다: `feature/event-collect`, `feat: add event API`
- PR 템플릿의 "관련 이슈" 칸은 비워 둔다.
- GitHub Issues로 임시 관리하지 않는다. 할 일은 `qa` 레포 README 체크리스트와 팀 메신저로 관리한다.
- Jira 확정 후 진행한 작업을 티켓으로 만들고 병합된 PR 링크를 붙여 이력을 잇는다.
