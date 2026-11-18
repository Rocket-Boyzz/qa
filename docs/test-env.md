# 테스트 환경 (docker-compose.test.yml)

develop 소스로 postgres·ai·backend·frontend를 띄워 QA 테스트(`api-tests/`, `e2e/`)를 실행하는 환경입니다(ROC-72, ROC-73). 배경은 [테스트 계획](test-plan.md) 7-8장입니다.

```
qa 레포 ─ scripts/test-env.sh up ─┬─ db       postgres:17            127.0.0.1:5432
                                   ├─ ai       infra/docker/ai.Dockerfile       127.0.0.1:8000
                                   ├─ backend  infra/docker/backend.Dockerfile  127.0.0.1:8080
                                   └─ frontend compose 안 Dockerfile(nginx)     127.0.0.1:3000
                                   그다음 test-data/seed.sql 적재
```

| 서비스 | 넣었나 | 비고 |
|---|---|---|
| db, backend, ai | 예 | |
| frontend | 예(ROC-73) | infra에 frontend Dockerfile이 없다(dev 배포는 `npm run build` 결과를 S3에 올리고 CloudFront가 `/api/*`를 backend로 보낸다). 그래서 compose의 `dockerfile_inline`으로 소스를 `npm run build`(`VITE_API_BASE_URL` 비움)한 뒤 nginx로 서빙하고, `docker/frontend-nginx.conf`가 CloudFront처럼 `/api/*`를 backend로 넘기고 확장자 없는 경로를 `index.html`로 보낸다. 같은 출처라 CORS 설정이 필요 없다. 접속 `http://localhost:3000`(`FRONTEND_PORT`로 변경) |

## 이미지는 소스에서 직접 빌드한다

이미지를 받는 방법은 둘이었고 **소스 빌드**를 골랐습니다. Dockerfile은 infra 레포의 것(`docker/backend.Dockerfile`, `docker/ai.Dockerfile`)을 그대로 써서 dev 배포와 같은 이미지가 됩니다.

| | ECR에서 받기 | 소스 빌드 (채택) |
|---|---|---|
| 이미지 | infra 배포 워크플로가 올린 것. 태그가 `<run_id>-<attempt>`뿐이고 `develop` 태그가 없다 | backend·ai·infra 레포를 받아 qa에서 직접 빌드 |
| 접근 권한 | AWS 자격 필요. 역할 신뢰 조건이 `repo:Rocket-Boyzz/infra:environment:dev`라서 qa 레포는 받을 수 없다. 받으려면 infra Terraform에 qa용 역할을 추가해야 한다 | 비공개 레포 읽기 토큰 하나(`APP_REPOS_TOKEN`) |
| 시점 | dev 배포가 끝난 커밋만 | 브랜치·PR·커밋을 골라 아무 때나 |
| 단점 | 위 권한 작업 + 배포 실패 시 테스트 불가 | 매번 Gradle·uv 빌드로 몇 분 걸리고 Actions 시간을 쓴다(캐시는 후속) |

ECR이 필요해지면(빌드 시간이 문제될 때) infra 담당에게 qa용 pull 역할을 요청합니다.

## 띄우기와 내리기

필요한 것: Docker(compose v2.18 이상), `python3`. `frontend`, `backend`, `ai`, `infra` 레포를 이 레포 **옆 폴더**에 두고 develop을 최신으로 받아 둡니다(`../frontend`, `../backend`, `../ai`, `../infra`). 다른 위치면 `SRC_DIR=/경로`를 지정합니다. 옆 폴더의 작업 중인 브랜치를 건드리고 싶지 않으면 `git archive origin/develop | tar -x -C <폴더>`로 내보낸 사본을 `SRC_DIR`로 쓸 수 있습니다.

```bash
scripts/test-env.sh up      # 빌드 → 기동 → 헬스체크 통과 대기 → 테스트 데이터 적재
scripts/test-env.sh down    # 컨테이너와 DB 데이터까지 삭제
```

- DB 비밀번호·JWT 서명 키·시드 운영자 비밀번호는 이 임시 환경 전용 **더미 기본값**이다(`docker-compose.test.yml`, `scripts/test-env.sh`, `api-tests/support.py`에 같은 값). 127.0.0.1에만 열리고 `down`으로 데이터까지 지워진다. 바꾸려면 `DB_PASSWORD`·`JWT_SECRET`·`OPERATOR_PASSWORD` 환경변수를 `up`과 pytest 양쪽에 지정한다.
- 5432 포트가 이미 쓰이면 `DB_PORT=5433 scripts/test-env.sh up`으로 띄우고, pytest에도 `PGPORT=5433`을 지정한다.
- 최신 compose(bake 빌더)는 Dockerfile이 빌드 컨텍스트 밖(infra)에 있으면 "additional privileges requested"로 빌드를 막는다. 스크립트가 `BUILDX_BAKE_ENTITLEMENTS_FS=0`을 지정해 허용한다(`docker compose`를 직접 실행하면 같은 환경변수를 지정한다).
- 메모리가 작으면(4GB 확인) `docker compose -f docker-compose.test.yml build ai`, `build backend`를 하나씩 먼저 실행한 뒤 `up`한다.
- `up`은 여러 번 실행해도 같다. 시드는 `on conflict do nothing`이다.

헬스체크(`up`이 이미 기다려 주고, 직접 볼 때):

| 대상 | 명령 | 정상 |
|---|---|---|
| backend | `curl -s localhost:8080/actuator/health` | `{"status":"UP"}` |
| ai | `curl -s localhost:8000/health` | `{"status":"ok"}` |
| 한 번에 | 아래 테스트 실행 | `test_smoke.py` 6개 통과(`test_event.py`도 함께 실행됨) |

테스트 실행(로컬):

```bash
python3 -m venv .venv && .venv/bin/pip install -r api-tests/requirements.txt   # 처음 한 번
.venv/bin/python -m pytest api-tests
```

E2E(`e2e/`)는 [`e2e/README.md`](../e2e/README.md)대로 `cd e2e && npm ci && npx playwright install chromium && npm test`로 실행합니다.

`api-tests/test_smoke.py`가 서비스 응답, 시드 상품, 소비자·기업·운영자 계정 얻기를 확인하고, `test_event.py`·`test_product_register.py`·`test_dashboard.py`가 각각 `event`·`product-register`·`dashboard.feature`의 `@API` 시나리오(AC-07·08·09)를 실행합니다([`api-tests/README.md`](../api-tests/README.md)).

backend가 아직 구현하지 않은 시나리오는 건너뜁니다. backend `.feature` 복사본(`BACKEND_FEATURES_DIR`, 기본 `../backend/src/test/resources/features`, Actions는 `.src/backend/...`)에서 `@todo`가 붙었거나 복사본에 없는 시나리오가 대상이고, 폴더가 없으면 모두 실행합니다.

## 테스트 데이터

| 데이터 | 넣는 방법 | 내용 |
|---|---|---|
| 진열 중 기존 상품 | `test-data/seed.sql` | `QA 샘플 상품 A`(3,000원), `QA 샘플 상품 B`(4,500원). 둘 다 `productType = existing`, `status = listed`. 카테고리 `QA 식품 > QA 카테고리 > QA 세부 카테고리`(id 9001~9003, 네이버 코드 `QA-9001`~`QA-9003`) |
| 운영자 | `test-data/seed.sql` | 로그인 아이디 `qa_operator`, 비밀번호는 `OPERATOR_PASSWORD`(더미 기본값 `api-tests/support.py`). 운영자는 가입 API가 없어 SQL로 넣고, 비밀번호 해시는 `scripts/spring_scrypt.py`가 만든다(backend와 같은 scrypt 형식) |
| 소비자 | 테스트가 만든다(`api-tests/support.py`의 `signup_consumer`) | 연령대·성별만 가진 계정. 아래 설명 |
| 기업 | 테스트가 가입 API로 만든다(`POST /api/v1/companies`) | 가짜 사업자번호(숫자 10자리)와 무작위 아이디. `test_smoke.py::test_company_can_sign_up` 참고 |

상품 A·B의 UUID는 시드에 고정돼 있습니다(`aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa`, `bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb`). 테스트는 UUID를 외우지 말고 `GET /api/v1/products`로 이름을 찾아 쓰는 편이 안전합니다.

### 소비자 토큰 얻는 방법

소비자 로그인은 카카오·네이버·구글 소셜 로그인뿐이라 외부 제공자 없이는 토큰이 없습니다. backend 코드(`JwtTokenService`, `ConsumerController`)를 보면 가입 완료 API `PUT /api/v1/consumers/me/profile`이 **가입용 토큰**(`signupToken`)을 Authorization으로 받습니다. 가입용 토큰은 `JWT_SECRET`으로 서명한 HS256 JWT이므로 테스트가 직접 서명합니다.

1. 헤더 `{"alg":"HS256","typ":"JWT"}`, 클레임 `{"typ":"signup","provider":"kakao","providerUid":"qa-<uuid>","iat":…,"exp":…}`를 `JWT_SECRET`(더미 기본값 `docker-compose.test.yml`)으로 서명한다.
2. `PUT /api/v1/consumers/me/profile`에 `Authorization: Bearer <가입용 토큰>`과 `{nickname, ageGroup, gender}`를 보낸다.
3. 응답의 `accessToken`과 `id`를 쓴다. 실제 가입 경로를 지나므로 `consumer`·`consumerIdentity` 행이 정상으로 생기고, 이벤트·주문 API가 프로필의 연령대·성별을 읽는다.

SQL로 `consumer` 행을 직접 넣고 accessToken을 서명하는 방법도 있지만, 가입 규칙(닉네임 중복·연령대 값)을 우회하게 되어 쓰지 않았습니다. 이 방법은 서명 키를 아는 테스트 환경에서만 쓸 수 있고 운영·dev 환경에는 쓰지 않습니다.

## 외부 서비스 호출

| 대상 | 현재 상태 | 테스트 환경에서 막는 방법 |
|---|---|---|
| LLM | ai의 인사이트·1차 분석(요소 분해·카테고리 분류)·설명 초안이 LLM을 부른다 | `OPENAI_API_KEY`를 compose에 넘기지 않고 ai에 `LLM_MODE=mock`을 켠다(ai ROC-243). mock은 입력을 그대로 옮긴 고정 형식 응답이라 문장 품질은 보지 않는다. 네이버 결과가 ok인 요소의 트렌드 해석은 mock이 아니지만, backend에 네이버 키가 없어 항목이 모두 failed로 가므로 부르지 않는다 |
| 네이버 트렌드 API | backend가 호출한다(ROC-226, 키 `NAVER_DATALAB_*`·`NAVER_SEARCHAD_*`) | 키를 넣지 않는다. 비우면 backend가 부르지 않고 요소를 failed(AUTH)로 둔다(TC-AIREG-009가 이 상태를 쓴다) |
| 소셜 로그인(카카오·네이버·구글) | backend가 제공자 서버를 호출한다 | `*_CLIENT_ID/SECRET`을 넣지 않는다. 비우면 호출 없이 400 `UNSUPPORTED_PROVIDER` |
| 이미지 저장소(S3) | | `STORAGE_TYPE=local`, 저장 폴더를 `/tmp/local-storage`로 둔다(컨테이너 사용자가 `/app`에 쓸 수 없어서). backend는 로컬 파일을 내려 주지 않아, 이 폴더를 qa의 `.local-storage/`로 frontend(nginx)와 나눠 쓰고 `IMAGE_PUBLIC_BASE_URL=http://localhost:3000/local-storage`로 nginx가 내려 준다(dev의 CloudFront `/product-images/*`와 같은 역할). `up`이 시드 상품 A·B 사진(1×1 PNG)도 이 폴더에 둔다 |

backend는 `AI_BASE_URL=http://ai:8000`으로 ai 컨테이너를 부릅니다(`docker-compose.test.yml`). `AI_SERVICE_TOKEN`은 양쪽 다 비워 서비스 토큰 검증을 하지 않습니다. ai는 LLM mock으로 작업을 끝냅니다(위 LLM 행). "AI 서버에 요청이 가지 않는다"는 ai 컨테이너 접근 로그의 `POST /ai/v1/insights` 줄 수로 확인합니다(컨테이너 이름 `naeil-qa-ai-1`, 바꾸려면 `AI_CONTAINER`).

## GitHub Actions

워크플로 `.github/workflows/test-env.yml`(Actions > **Test env** > Run workflow, 수동 실행)이 위 `up` → `pytest api-tests` → E2E(`npm test`)를 실행합니다. E2E는 frontend 복사본 `.feature`(워크플로가 받은 `.src/frontend/src/features`)에서 `@todo`가 있거나 없는 시나리오를 건너뜁니다. 실패하면 Playwright 리포트·스크린샷·trace를 artifact `playwright-report`로 올립니다. 실행 요약에 테스트한 frontend·backend·ai·infra 커밋 SHA를 남깁니다. frontend·backend·ai·infra의 브랜치·커밋을 입력으로 고를 수 있습니다(기본 `develop`).

### 실행할 곳 (GitHub 서버 / gram)

두 워크플로(Test env·Test dev)는 레포 변수 `QA_RUNS_ON`으로 실행할 곳을 고릅니다(Settings > Secrets and variables > Actions > Variables).

| `QA_RUNS_ON` | 실행할 곳 |
|---|---|
| 없음(기본) | GitHub 서버 `ubuntu-latest`. 조직 무료 시간(월 2,000분)을 쓴다 |
| `["self-hosted","macmini","qa"]` | 팀 맥미니(macOS + OrbStack Docker)에 등록한 runner. 무료 시간을 쓰지 않는다. 다른 PC면 그 runner 라벨을 쓴다(예: Windows WSL2 PC는 `gram`) |

- 그 PC가 꺼져 있으면 self-hosted 작업은 대기 상태로 멈춘다. 그때는 변수를 지우면 GitHub 서버로 돌아간다: `gh variable delete QA_RUNS_ON -R Rocket-Boyzz/qa`
- 맥미니로 바꾸기: `gh variable set QA_RUNS_ON --body '["self-hosted","macmini","qa"]' -R Rocket-Boyzz/qa`
- self-hosted는 실행 뒤에도 컨테이너가 남으므로 Test env 마지막 단계가 `scripts/test-env.sh down`으로 내린다. Docker 이미지는 쌓이니 가끔 `docker system prune -af`로 정리한다
- runner가 하나면 작업을 하나씩 처리한다. Test env는 고정 포트를 써서 같은 PC에서 두 개가 동시에 돌면 부딪힌다

#### 맥미니 runner 준비 (2026-11-11 해 둠)

조직 runner 세 개(Settings > Actions > Runners). 맥미니 M4·24GB, 사용자 `parktaejung`의 로그인 사용자 서비스(`./svc.sh`)로 돈다.

| runner | 폴더 | 라벨 | 맡는 일 |
|---|---|---|---|
| `macmini-1` | `~/actions-runner` | `macmini`, `qa` | qa Test env·Test dev(`QA_RUNS_ON=["self-hosted","macmini","qa"]`)와 다른 레포 CI |
| `macmini-2` | `~/actions-runner-2` | `macmini` | 다른 레포 CI |
| `macmini-3` | `~/actions-runner-3` | `macmini` | 다른 레포 CI(2026-11-12 추가) |

- qa 작업은 `qa` 라벨로 `macmini-1`에만 보낸다. Test env의 고정 포트가 같은 PC에서 겹치지 않게 하려는 것이다
- frontend·backend·ai의 `ci.yml`·`request-dev-deploy.yml`과 infra `deploy-dev.yml`은 각 레포 변수 `CI_RUNS_ON`(지금 `["self-hosted","macmini"]`)을 따른다. 조직이 Free 플랜이라 비공개 레포는 조직 변수를 읽지 못해서 레포마다 둔다. 맥미니가 꺼져 있으면 레포마다 지운다:
  `for r in frontend backend ai infra; do gh variable delete CI_RUNS_ON -R Rocket-Boyzz/$r; done`
- infra Deploy dev용으로 Homebrew `bash`(5.x, 스크립트의 `declare -A`·`mapfile`)와 `awscli`를 설치했다. 이미지는 dev EC2(x86_64)에 맞춰 `linux/amd64`로 빌드한다(OrbStack 에뮬레이션)

- Docker: OrbStack(로그인 시 시작, 메모리 12GB). `docker`가 `~/.orbstack/bin`에 있어 runner의 `~/actions-runner/.path` 맨 앞에 넣었다
- Python: `actions/setup-python`은 macOS에서 설치 위치를 `/Users/runner/hostedtoolcache`로 고정하고 `sudo installer`로 설치한다. runner는 sudo 비밀번호를 넣을 수 없어서 한 번 손으로 준비했다
  ```bash
  sudo mkdir -p /Users/runner/hostedtoolcache && sudo chown -R parktaejung:staff /Users/runner
  # setup-python이 받는 python-versions 릴리스(python-<버전>-darwin-arm64.tar.gz)를 풀고 그 폴더에서(터미널에서 sudo 비밀번호 입력)
  AGENT_TOOLSDIRECTORY=/Users/runner/hostedtoolcache bash setup.sh
  ```
  지금 3.13.17이 있다. 워크플로의 `python-version`을 바꾸면 그 버전도 같은 방법으로 넣어야 한다(없으면 setup-python 단계에서 `sudo: a password is required`로 실패). 비밀번호 없는 sudo는 모든 워크플로에 root를 주는 셈이라 쓰지 않는다
- FileVault가 켜져 있어 자동 로그인을 쓸 수 없다. 재부팅·정전 뒤에는 누군가 로그인해야 runner와 OrbStack이 뜬다(그동안은 위처럼 변수를 지워 GitHub 서버로)
- 각 runner 폴더의 `.env`에 아래 두 줄이 있어야 한다. runner를 새로 만들 때 `.path`(docker 경로)와 함께 꼭 넣는다
  - `DOCKER_CONFIG=<runner 폴더>/.docker`: 그 폴더의 `config.json`은 `{"auths":{},"credHelpers":{"runner.invalid":"none"}}`, `cli-plugins`는 `~/.docker/cli-plugins`로 심링크. 로그인 정보가 없으면 docker가 키체인을 고르는데, 서비스로 도는 runner는 키체인 확인 창을 못 띄워 ECR 로그인이 `User interaction is not allowed (-25308)`로 실패한다
  - `COPYFILE_DISABLE=1`: macOS tar가 `._<파일명>`(확장 속성)을 넣지 않게 한다. 넣으면 infra 배포에서 서버 Grafana가 그 파일을 yaml로 읽다 멈췄다(2026-11-12, infra #38)
- runner는 24GB라 3개가 적당하다. 더 두려면 폴더를 따로 만들어 `config.sh`를 이름만 바꿔 다시 실행한다. 등록 토큰은 `gh api -X POST orgs/Rocket-Boyzz/actions/runners/registration-token -q .token`(조직 관리자, `admin:org` 권한)으로 받으면 화면에 남지 않는다

### GitHub Secret (qa 레포에 등록)

| 이름 | 용도 | 만드는 법 |
|---|---|---|
| `APP_REPOS_TOKEN` | 비공개 레포 `frontend`, `backend`, `ai`, `infra`를 checkout | fine-grained 토큰. Repository access는 위 **네 레포**, 권한은 Contents **Read-only**. 등록 위치 `Rocket-Boyzz/qa` Settings > Secrets and variables > Actions. 값이 없으면 워크플로가 첫 단계에서 이유를 알리고 멈춘다 |

다른 Secret은 필요 없습니다. DB 비밀번호·JWT 서명 키·운영자 비밀번호는 임시 환경 전용 더미 기본값을 쓰고, AWS 자격은 ECR을 쓰지 않아 필요 없으며, `OPENAI_API_KEY`는 일부러 넣지 않습니다. 토큰이 만료되면 첫 단계(checkout)에서 실패하므로 새로 발급해 Secret을 바꿉니다.

## dev 서버 대상 (test-dev.yml)

배포된 dev 서버(`https://naeil-market.kro.kr`, infra `docs/deploy-dev.md`)에 같은 api-tests·e2e를 돌립니다. 워크플로 `.github/workflows/test-dev.yml`(Actions > **Test dev**)은 빌드하지 않고 dev 주소로 바로 테스트합니다. Actions > **Test dev** > Run workflow로 수동 실행합니다(입력은 `.feature` 복사본을 읽을 backend·frontend 브랜치, 기본 `develop`). 결정(2026-11-10): 소비자는 dev 서명 키로 가입용 토큰을 서명해 만든다, AI 시나리오도 실제 LLM으로 모두 돌린다, 테스트 데이터는 [QA] 이름 + 끝에 내리기. 배포 뒤 자동 실행은 하지 않기로 했다(2026-11-11).

| | 임시 환경(test-env.yml) | dev 서버(test-dev.yml) |
|---|---|---|
| 서비스 | 러너에서 develop 소스로 빌드 | 이미 배포된 것(빌드 없음) |
| LLM·네이버 | LLM mock, 네이버 키 없음 | 실제 LLM(dev 월 예산 안에서), 실제 네이버 API |
| 시드 데이터 | `up`이 `seed.sql`을 넣음 | 없음. 상품 A·B는 실제 등록 상품에서 고르고, 운영자는 QA 관리자 계정(아래) |
| 데이터 | `down`으로 모두 지움 | 진열한 상품은 끝에 내리고(`api-tests/conftest.py` `hide_listed`, `e2e/fixtures.ts` `hideListed`), 마지막 단계에서 테스트가 만든 [QA] 기업·QA 소비자와 딸린 데이터를 DB·S3에서 지운다(아래 "테스트 데이터 지우기") |
| 건너뛰는 단계 | 없음 | `TEST_TARGET=dev`: DB 직접 조회(RDS 비공개), AI 서버 접근 로그·헬스(AI 서버 비공개), 네이버 키 없음을 전제로 한 TC-AIREG-009. 실행 요약 "건너뛴 이유"에 남는다 |
| 대기 시간 | AI 작업 60초, E2E 시나리오 30초 | AI 작업 300초, E2E 시나리오 180초(Environment 변수로 변경) |

dev 테스트는 하나씩만 돈다(`concurrency: test-dev`). 같은 dev 서버에 두 실행이 겹치면 데이터가 섞이기 때문입니다.

### 처음 한 번 설정

**1. qa 레포 Environment `dev`** (Settings > Environments > `dev`). Deployment branches는 `develop`만 둔다(PR 브랜치에서 dev 비밀값을 쓰지 못하게).

| 종류 | 이름 | 값 |
|---|---|---|
| Variable | `DEV_BASE_URL` | `https://naeil-market.kro.kr` (infra Environment dev의 같은 이름 값) |
| Variable | `OPERATOR_LOGIN_ID` | QA 관리자 아이디(아래 2) |
| Variable(선택) | `AI_JOB_TIMEOUT_SECONDS`, `E2E_TIMEOUT_MS` | 비우면 300, 180000 |
| Secret | `JWT_SECRET` | dev backend의 JWT 서명 키(infra Environment dev `JWT_SECRET`과 같은 값). GitHub Secret은 다시 읽을 수 없어 infra 담당이 backend 서버 `.env`에서 꺼내거나, 새 값을 만들어 infra·qa 양쪽을 바꾼다(바꾸면 dev 로그인 세션이 모두 끊긴다) |
| Secret | `OPERATOR_PASSWORD` | QA 관리자 비밀번호(아래 2) |
| Secret | `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | 테스트 데이터 지우기·dev Prometheus 지표 읽기용 AWS 키(`scripts/dev_ssm.sh`). backend 서버 인스턴스에 `ssm:SendCommand`(AWS-RunShellScript)·`ssm:GetCommandInvocation`만 있으면 된다. 없으면 지우기 단계는 경고만 남기고 지표 표의 dev Prometheus 줄은 "건너뜀"이다 |
| Variable | `BACKEND_INSTANCE_ID` | dev backend 서버 인스턴스 ID(infra Environment dev의 같은 이름 값) |
| Secret | `APP_REPOS_TOKEN` | 레포 Secret으로 이미 있다(backend·frontend `.feature` 복사본 checkout) |

이 서명 키가 있으면 dev의 어떤 토큰이든 만들 수 있다. qa 레포 쓰기 권한이 있는 사람만 워크플로를 고칠 수 있고, Environment는 develop에서만 열린다.

**2. QA 운영자 계정** dev에는 QA 시드를 넣지 않는다(2026-11-12, 11-11에 넣었던 시드는 infra가 지움). 운영자는 가입 API가 없어 담당자가 dev에 만든 QA 관리자 계정을 쓴다. 그 아이디를 Variable `OPERATOR_LOGIN_ID`, 비밀번호를 Secret `OPERATOR_PASSWORD`로 둔다.

```bash
gh variable set OPERATOR_LOGIN_ID --env dev -R Rocket-Boyzz/qa --body '<QA 관리자 아이디>'
gh secret set OPERATOR_PASSWORD --env dev -R Rocket-Boyzz/qa   # 프롬프트에 비밀번호 입력(화면·채팅에 남기지 않는다)
```

**상품 A·B는 실제 등록 상품** 문장의 "진열 중인 (기존) 상품 A·B"는 실행할 때 고른다(`api-tests/support.py` `reference_products`, `e2e/support.ts` `referenceProducts`). 대표 이미지가 있는 진열 중 기존 상품이 두 개 이상인 세부 카테고리 중 번호가 가장 작은 것을 쓰고, 그 안에서 이름순으로 A·B를 정한다. 테스트가 진열하는 상품도 이 세부 카테고리에 넣고 끝에 내린다. 임시 환경은 시드 상품만 있어 그대로 `QA 샘플 상품 A`(3,000원)·`B`가 뽑힌다.
- dev에서는 문장의 가격(3,000원)·소개문과 실제 상품 값이 달라 문장 값 대신 실제 값으로 확인한다(`check_sentence_price`, `ON_DEV`).
- 테스트 소비자의 조회·가상 주문이 실제 상품에 남는다. 그 상품 기업의 대시보드·같은 카테고리 비교 값에 섞일 수 있다.
- dev에 그런 세부 카테고리가 없으면 스모크 `test_reference_products_are_listed`가 실패하고 이유를 남긴다.

배포 뒤 자동 실행(infra Deploy dev가 이 워크플로를 부르는 방식)은 하지 않기로 했다(2026-11-11). 필요해지면 qa에 Actions 쓰기 권한만 준 토큰을 infra Secret으로 두고 Deploy dev 끝에 `gh workflow run test-dev.yml -R Rocket-Boyzz/qa --ref develop -f backend_ref=… -f frontend_ref=…`를 더한다.

### 테스트 데이터 지우기

backend에는 지우는 API가 없고 dev DB는 backend 서버에서만 접속된다. 그래서 Test dev 마지막 단계(테스트가 실패해도 실행)가 `scripts/dev_cleanup.sh`로 AWS SSM 명령을 backend 서버에 보내고, 서버가 자기 `.env`의 DB 접속 정보로 `scripts/dev_cleanup.sql`을 실행한다. 지운 업로드·생성 이미지 파일은 서버에서 S3에서도 지운다. 표별로 지운 행 수는 실행 요약 "지운 QA 데이터"에 남는다.

- 지우는 대상은 테스트가 만드는 값으로만 고른다: 이름 `[QA] `·아이디 `qa_`로 시작하는 기업, 닉네임·소셜 고유 ID가 `qa-`로 시작하는 소비자. 그 기업의 등록 건·상품·이미지·AI 인사이트·월드컵, 그 상품과 QA 소비자의 이벤트·주문까지 한 트랜잭션으로 지운다. 실제 소비자 주문에 QA 상품이 들어 있으면 그 품목만 지운다
- 사람이 만든 계정(예: `QA 수동테스트 기업`, `QA테스터1`)은 표시가 달라 남는다
- 그 실행이 만든 것만이 아니라 표시가 붙은 QA 데이터를 모두 지운다. 같은 시각에 dev로 다른 QA 테스트를 돌리고 있으면 그 데이터도 지워진다
- 손으로 돌리기: `BACKEND_INSTANCE_ID=… AWS_ACCESS_KEY_ID=… AWS_SECRET_ACCESS_KEY=… scripts/dev_cleanup.sh`
- 임시 환경에서 SQL만 확인: `docker compose -f docker-compose.test.yml exec -T db psql -U naeil -d naeil < scripts/dev_cleanup.sql`

### 실행 결과 읽기

실행 요약 맨 위에 대상 주소와 `.feature` 복사본 커밋, 아래에 API·E2E 각각 TC별 통과·실패·건너뜀 표가 붙는다(`scripts/results_summary.py`). 그 아래 레포별·연결점별 지표 표의 서버 측 응답·커넥션 풀·AI 작업·서버 자원 줄은 dev backend 서버 안 Prometheus를 SSM으로 읽은 "이 실행 시간대 dev 전체" 값이다(`performance/README.md` "레포별·연결점별 지표"). 이미지 크기 줄만 "건너뜀"이다. 실패가 dev에서만 나면 실제 LLM 응답이 검사에 걸렸는지(AI 작업 실패 사유), 다른 사람이 만든 dev 데이터 때문인지, 테스트 중에 infra Deploy dev가 돌았는지 먼저 본다. 워크플로는 시작할 때 돌고 있는 Deploy dev가 끝나기를 기다리지만(최대 30분) 테스트 도중에 시작된 배포는 막지 못한다. 그때는 다시 실행한다. RTM에 dev 결과를 근거로 적을 때는 "dev run 번호"로 임시 환경 결과와 구분한다.

## 확인한 것과 확인하지 못한 것

| | 상태 |
|---|---|
| 서명한 가입용 토큰의 형식 | 확인함. PyJWT로 헤더·클레임·서명을 독립 검증했고, 클레임은 backend `JwtTokenService`와 대조 |
| 시드 운영자의 비밀번호 해시 | 확인함. 같은 방식으로 만든 해시를 backend와 같은 라이브러리(spring-security-crypto 7.1.2, `defaultsForSpringSecurity_v5_8`)로 검증 |
| `docker-compose.test.yml`, `scripts/test-env.sh up` | **로컬에서 실제로 실행함**(OrbStack, Docker 29.8.2, Compose v5.5.0, 메모리 약 4GB, backend·ai·infra는 `origin/develop`을 내보낸 사본). 빌드·기동·헬스체크 통과, 시드 적재, `up` 재실행(시드 멱등) 확인. 빌드는 `BUILDX_BAKE_ENTITLEMENTS_FS=0`이 있어야 한다(위) |
| `test-data/seed.sql` | 실제 PostgreSQL 17(backend Flyway V1~V4 적용 뒤)에 적재 확인. 상품 2개·운영자 1개·카테고리 3개, 재실행해도 같다 |
| `api-tests/test_smoke.py` | 6개 모두 통과(서비스 응답, 시드 상품, 소비자 가입, 기업 가입, 운영자 로그인) |
| GitHub Actions 워크플로 | 실행함. Secret `APP_REPOS_TOKEN` 등록 뒤 develop·PR 브랜치로 여러 번 실행해 통과(2026-11-04 qa #43 브랜치: API 43 passed·35 skipped, E2E 8 passed·5 skipped) |
| `api-tests/` 전체 | 2026-11-03 develop(backend·frontend·ai·infra 최신)으로 실행: **37 passed, 17 skipped, 0 failed**(약 23초). skipped 17개는 backend `@todo`·복사본에 없는 시나리오와, 실제 오늘이 "오늘이 2026-11-15이고"보다 이른 TC-DASH-008 주별 퍼널 1건(backend 시계를 바꿀 수 없어 그날 이후 자동 실행. 날짜를 14일 앞당긴 임시 사본으로 로직은 통과 확인). 2000명 시나리오(TC-DASH-004 사사오입)는 가입·조회를 병렬 호출해 몇 초 안에 끝난다. backend ROC-172(수정본 필수값 `keyFeatures`·`description`)와 ROC-126(xfail 제거)을 반영했다 |
| frontend 컨테이너와 `e2e/` | 로컬에서 실제 실행함. `up`(frontend 포함) 뒤 `npm test`: **8 passed, 11 skipped**(TC-AUTH-006 7행, TC-SHOP-016 통과. 나머지는 frontend 복사본에서 `@todo`이거나 없음). frontend가 구현했는데(`@todo` 없음) 연결 코드가 없으면 실패하는 것도 확인함 |
| `test-dev.yml`(dev 서버) | 실행함. 2026-11-11 develop 기준 run 42936438543: **API 14 passed · 0 failed**, **E2E 14 passed · 0 failed**. dev라서 건너뛴 API 35개(DB 직접 조회 32, AI 서버 로그·헬스 2, 네이버 실패 전제 1). 진열한 테스트 상품 정리 실패 0 |
| 맥미니 runner(`QA_RUNS_ON=["self-hosted","macmini"]`) | 실행함(2026-11-11). Test env run 42979269099: API 48 passed, E2E 14 passed(GitHub 서버와 같음). Test dev run 42979281971: API 14 passed는 같고, E2E는 frontend ROC-282가 `@todo`를 지운 시나리오 17개의 연결 코드가 없어 `Missing step`으로 실패(runner와 무관) |

## 후속

- E2E 연결 코드 추가(TC-DASH-004 15% 화면, TC-REG-007 장보기 숨김. frontend 구현 후)
- backend에 네이버 API mock이 생기면 compose에 반영(지금은 키가 없어 항목이 failed로 간다)
- 빌드 시간이 길면 Docker 빌드 캐시(`type=gha`) 또는 ECR pull로 전환
- 정기 실행(`schedule`)·병합 시 자동 실행(`repository_dispatch`)은 환경이 안정된 뒤에(test-plan 7장)
