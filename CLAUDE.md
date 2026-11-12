# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 이 레포

내일의 장(기업용 신제품 수요 검증 테스트베드)의 QA 전용 비공개 레포다. 서비스 소스 코드는 없고, 개발 레포(`frontend`, `backend`, `ai`, `infra`)가 **연결된 상태**에서 요구사항을 충족하는지 확인하는 문서와 테스트만 둔다. 버그 수정은 여기가 아니라 해당 개발 레포에서 한다.

문서는 모두 한국어로 쓴다.

## 현재 상태

통합 테스트(`api-tests/`)와 E2E(`e2e/`)가 실제로 돈다. 실행법·결과 읽는 법은 `README.md`, 환경 세부(시드 데이터, 소비자 토큰, 외부 호출 차단)는 `docs/test-env.md`가 원본이다.

- **Test env**(`.github/workflows/test-env.yml`): 수동 실행만 있다. 개발 레포 4개의 브랜치를 골라 소스로 빌드해 띄우고 ③ 통합 테스트 → ④ E2E를 돌린다. Secret은 `APP_REPOS_TOKEN` 하나.
- **Test dev**(`.github/workflows/test-dev.yml`): 배포된 dev 서버에 같은 테스트를 빌드 없이 돌린다. Actions에서 수동 실행만 한다(배포 뒤 자동 실행은 안 하기로 함). 값은 qa Environment `dev`(DEV_BASE_URL, JWT_SECRET, OPERATOR_PASSWORD). `TEST_TARGET=dev`면 DB 직접 조회·AI 서버 로그 단계를 건너뛰고, 진열한 테스트 상품은 끝에 내린다(`docs/test-env.md` "dev 서버 대상").
- **로컬**: `scripts/test-env.sh up` → `python -m pytest api-tests -rs` → `cd e2e && npm test` → `scripts/test-env.sh down`. 소스와 `.feature` 복사본은 옆 폴더(`../backend` 등)를 읽으니, 결과는 그 폴더의 체크아웃 브랜치를 따른다.
- **`api-tests/`**(pytest-bdd): `.feature` 하나에 `test_<영역>.py` 하나. 테스트 파일이 없는 `.feature`는 수집되지 않는다. `@API`가 아닌 시나리오, `QA_PENDING`, backend 복사본이 `@todo`이거나 없는 `@BE` 시나리오는 `conftest.py`가 건너뛴다.
- **`e2e/`**(playwright-bdd): 문장 연결 코드는 `e2e/steps/steps.ts`. frontend 복사본이 `@todo`이거나 없으면 건너뛰고, `@todo`가 빠졌는데 연결 코드가 없으면 실패한다.
- `performance/`: 대시보드 표시 시간(TC-DASH-015)은 `performance/dashboard.sh`(JMeter·Playwright), 이벤트 수집률(TC-EVT-007)은 `performance/events.sh`(JMeter·DB 대조)로 잰다. `postman/`은 아직 없다. 명령을 지어내지 말고 각 README와 `docs/test-plan.md`를 따른다.

## 문서 흐름

```
Confluence 요구사항정의서 → docs/rtm.csv → test-cases/*.feature → 각 개발 레포 .feature (@todo로 복사)
```

- **`docs/rtm.csv`가 중심이다.** 요구사항 1행에 TC ID를 `;`로 연결한다. 컬럼·ID 접두사(`FR`/`AIR`/`BR`/`NFR`/`AC`/`QA`/`TC`) 뜻은 `docs/README.md`에 있다.
- 요구사항 번호는 Confluence `VZCMZ` 요구사항정의서 **원문** 번호를 따른다. 스키마·API 명세가 인용하는 번호는 원문과 다르다(예: 가상 결제는 원문 FR-026, 명세는 FR-027). 대응표는 `docs/README.md` 끝과 `docs/project-context.md` 11-2.
- 문서끼리 충돌하면 **최신 결정**을 따른다(`docs/project-context.md` 11장). 구버전 요구사항 xlsx는 참고용이고 RTM·TC 기준으로 쓰지 않는다.
- TC ID는 `TC-<영역>-<3자리>`이고 RTM에 배정된 번호를 쓴다. 지운 번호는 재사용하지 않는다.
- TC는 Gherkin `.feature`로 쓴다(ADR-024). 태그(TC ID·우선순위·요구사항·계층), 문장 규칙, 설계 기법, 템플릿은 `test-cases/README.md`를 따른다. 영역 파일은 그 영역의 첫 TC를 쓸 때 만든다. TC를 쓰면 RTM `status`를 `작성`으로 바꾼다.
- 이 레포 원본에는 `@todo`를 붙이지 않는다. 개발 레포에 계층 태그에 맞는 시나리오만 문장 그대로 복사하면서 `@todo`를 붙인다. TC를 바꾸면 원본을 먼저 고치고 복사본은 해당 레포에 PR로 갱신한다. 개발 레포의 Claude는 이 레포를 읽을 수 없으니 복사본에는 그 레포 범위만 넣는다.
- 개발 레포 쪽 규칙(`@todo`에서 시작하는 TDD, 레포별 실행 방법)은 `.claude/skills/bdd-test/`가 원본이다. 고치면 각 레포 복사본도 PR로 갱신한다.

## 지킬 것

- 테스트 데이터·TC에 실제 개인정보를 쓰지 않는다. 소비자 속성은 연령대·성별만 쓴다.
- 기대값은 원천 이벤트(`behaviorEvent`)에서 손으로 재계산할 수 있어야 한다.
- 기준이 애매하면 혼자 정하지 않고 TC 메모에 질문을 남긴다. 미확정 항목은 `docs/project-context.md` 13장.
- 성능 결과(`*.jtl`, HTML 리포트)와 Postman 로컬 환경 파일은 커밋하지 않는다(`.gitignore`).

## Git

`git-convention` 스킬을 따른다. Jira 키는 `ROC`.

- 브랜치 `type/ROC-번호`(예: `docs/ROC-24`), 커밋·PR 제목 `[ROC-번호] type: 변경 내용`, PR 대상은 `develop`.
- PR 본문은 `.github/pull_request_template.md`를 쓰고, 실행하지 않은 검증은 "미실행"으로 적는다.
- `docs/test-plan.md` 10장의 "Jira 확정 전 임시 운영"(이슈 키 없이 작업)은 지난 규칙이다.

## 로컬 스킬·에이전트

- `/task-context ROC-123`: `docs-reader` 서브에이전트로 Jira Task와 필요한 Confluence 문서를 불러온다. 세션에서 이미 띄웠으면 이어서 부른다.
- `adr`: 결정 기록. 팀 공통은 Confluence, 이 레포만의 결정은 `docs/adr/`.
- `bdd-test`: 개발 레포에 배포하는 BDD 테스트 규칙의 원본. 이 레포에서는 `.feature` 문장 규칙을 확인할 때 참고한다.
- `repo-audit`: 개발 레포 검수(시나리오 동기화, 남은 `@todo`, 실행 환경, RTM 갱신 후보, CI·PR)와 `.feature` 복사본 최신화. 복사는 손으로 하지 않고 `feature_sync.py write`로 한다.
- `api-convention`, `ai-agent-rules`: API 테스트·AI 검증 TC를 쓸 때 오류 형식·상태 코드·금지 표현 기준으로 참고한다.
