# 테스트 환경 (docker-compose.test.yml)

develop 소스로 postgres·ai·backend를 띄워 QA 테스트(`api-tests/`)를 실행하는 환경입니다(ROC-72). 배경은 [테스트 계획](test-plan.md) 7-8장입니다.

```
qa 레포 ─ scripts/test-env.sh up ─┬─ db       postgres:17            127.0.0.1:5432
                                   ├─ ai       infra/docker/ai.Dockerfile       127.0.0.1:8000
                                   └─ backend  infra/docker/backend.Dockerfile  127.0.0.1:8080
                                   그다음 test-data/seed.sql 적재
```

| 서비스 | 넣었나 | 비고 |
|---|---|---|
| db, backend, ai | 예 | |
| frontend | **아니오** | Dockerfile·이미지 빌드 방법이 없다. dev 배포는 `npm run build` 결과를 S3에 올리고 CloudFront가 `/api/*`를 backend로 보낸다(infra `docs/deploy-dev.md`). E2E(ROC-73)에서 정적 파일 서버와 `/api` 전달을 정해 추가한다 |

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

필요한 것: Docker(compose v2.18 이상), `openssl`, `python3`. `backend`, `ai`, `infra` 레포를 이 레포 **옆 폴더**에 두고 develop을 최신으로 받아 둡니다(`../backend`, `../ai`, `../infra`). 다른 위치면 `SRC_DIR=/경로`를 지정합니다.

```bash
scripts/test-env.sh up      # 빌드 → 기동 → 헬스체크 통과 대기 → 테스트 데이터 적재
scripts/test-env.sh down    # 컨테이너와 DB 데이터까지 삭제
```

- 처음 `up`하면 `.env.test`를 만든다(DB 비밀번호·JWT 서명 키·시드 운영자 비밀번호를 무작위로 생성, 커밋하지 않음). 지우고 다시 `up`하면 새 값이 만들어지니 `down`을 먼저 한다.
- 5432 포트가 이미 쓰이면 `DB_PORT=5433 scripts/test-env.sh up`처럼 지정한다(처음 만들 때만 적용).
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
set -a; . ./.env.test; set +a                                                  # 서명 키·DB 접속 정보
.venv/bin/python -m pytest api-tests
```

`api-tests/test_smoke.py`가 서비스 응답, 시드 상품, 소비자·기업·운영자 계정 얻기를 확인하고, `api-tests/test_event.py`가 `test-cases/event.feature`의 `@API` 시나리오를 실행합니다([`api-tests/README.md`](../api-tests/README.md)).

## 테스트 데이터

| 데이터 | 넣는 방법 | 내용 |
|---|---|---|
| 진열 중 기존 상품 | `test-data/seed.sql` | `QA 샘플 상품 A`(3,000원), `QA 샘플 상품 B`(4,500원). 둘 다 `productType = existing`, `status = listed`. 카테고리 `QA 식품 > QA 카테고리 > QA 세부 카테고리`(id 9001~9003) |
| 운영자 | `test-data/seed.sql` | 로그인 아이디 `qa_operator`, 비밀번호는 `.env.test`의 `OPERATOR_PASSWORD`. 운영자는 가입 API가 없어 SQL로 넣고, 비밀번호 해시는 `scripts/spring_scrypt.py`가 만든다(backend와 같은 scrypt 형식) |
| 소비자 | 테스트가 만든다(`api-tests/support.py`의 `signup_consumer`) | 연령대·성별만 가진 계정. 아래 설명 |
| 기업 | 테스트가 가입 API로 만든다(`POST /api/v1/companies`) | 가짜 사업자번호(숫자 10자리)와 무작위 아이디. `test_smoke.py::test_company_can_sign_up` 참고 |

상품 A·B의 UUID는 시드에 고정돼 있습니다(`aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa`, `bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb`). 테스트는 UUID를 외우지 말고 `GET /api/v1/products`로 이름을 찾아 쓰는 편이 안전합니다.

### 소비자 토큰 얻는 방법

소비자 로그인은 카카오·네이버·구글 소셜 로그인뿐이라 외부 제공자 없이는 토큰이 없습니다. backend 코드(`JwtTokenService`, `ConsumerController`)를 보면 가입 완료 API `PUT /api/v1/consumers/me/profile`이 **가입용 토큰**(`signupToken`)을 Authorization으로 받습니다. 가입용 토큰은 `JWT_SECRET`으로 서명한 HS256 JWT이므로 테스트가 직접 서명합니다.

1. 헤더 `{"alg":"HS256","typ":"JWT"}`, 클레임 `{"typ":"signup","provider":"kakao","providerUid":"qa-<uuid>","iat":…,"exp":…}`를 `.env.test`의 `JWT_SECRET`으로 서명한다.
2. `PUT /api/v1/consumers/me/profile`에 `Authorization: Bearer <가입용 토큰>`과 `{nickname, ageGroup, gender}`를 보낸다.
3. 응답의 `accessToken`과 `id`를 쓴다. 실제 가입 경로를 지나므로 `consumer`·`consumerIdentity` 행이 정상으로 생기고, 이벤트·주문 API가 프로필의 연령대·성별을 읽는다.

SQL로 `consumer` 행을 직접 넣고 accessToken을 서명하는 방법도 있지만, 가입 규칙(닉네임 중복·연령대 값)을 우회하게 되어 쓰지 않았습니다. 이 방법은 서명 키를 아는 테스트 환경에서만 쓸 수 있고 운영·dev 환경에는 쓰지 않습니다.

## 외부 서비스 호출

| 대상 | 현재 상태 | 테스트 환경에서 막는 방법 |
|---|---|---|
| LLM | ai 서버에 LLM 호출 코드가 아직 없다(ping 그래프뿐). **`LLM_MODE=mock` 같은 스위치도 없다** | `OPENAI_API_KEY`를 compose에 넘기지 않는다. 호출이 생기면 키가 없어 실패한다. mock 스위치는 ai 담당에게 필요 |
| 네이버 트렌드 API | ADR-025가 2026-10-30에 "backend가 호출"로 바뀌었지만 backend 코드에 호출이 아직 없다. 키 이름도 없다 | 키를 넣지 않는다. backend에 호출이 생기면 키 없음·가짜 서버 주소 스위치가 필요한지 확인한다 |
| 소셜 로그인(카카오·네이버·구글) | backend가 제공자 서버를 호출한다 | `*_CLIENT_ID/SECRET`을 넣지 않는다. 비우면 호출 없이 400 `UNSUPPORTED_PROVIDER` |
| 이미지 저장소(S3) | | `STORAGE_TYPE=local`, 저장 폴더를 `/tmp/local-storage`로 둔다(컨테이너 사용자가 `/app`에 쓸 수 없어서) |

backend가 AI 서버를 부르는 코드와 주소 환경변수도 아직 없습니다(infra `docs/deploy-dev.md` "아직 하지 않은 것"). 생기면 `docker-compose.test.yml`의 backend `environment`에 `http://ai:8000`을 넣습니다. 지금은 ai를 띄워 헬스체크만 확인합니다.

## GitHub Actions

워크플로 `.github/workflows/test-env.yml`(Actions > **Test env** > Run workflow, 수동 실행)이 위 `up` → `pytest api-tests`를 실행합니다. 실행 요약에 테스트한 backend·ai·infra 커밋 SHA를 남깁니다. backend·ai·infra의 브랜치·커밋을 입력으로 고를 수 있습니다(기본 `develop`).

### GitHub Secret (qa 레포에 등록)

| 이름 | 용도 | 만드는 법 |
|---|---|---|
| `APP_REPOS_TOKEN` | 비공개 레포 `backend`, `ai`, `infra`를 checkout | fine-grained 토큰. Repository access는 위 세 레포, 권한은 Contents **Read-only**. 등록 위치 `Rocket-Boyzz/qa` Settings > Secrets and variables > Actions. 값이 없으면 워크플로가 첫 단계에서 이유를 알리고 멈춘다 |

다른 Secret은 필요 없습니다. DB 비밀번호·JWT 서명 키·운영자 비밀번호는 실행마다 무작위로 만들고, AWS 자격은 ECR을 쓰지 않아 필요 없으며, `OPENAI_API_KEY`는 일부러 넣지 않습니다. E2E(ROC-73)에서 frontend를 받게 되면 토큰 권한에 `frontend`를 추가합니다.

## 확인한 것과 확인하지 못한 것

| | 상태 |
|---|---|
| 서명한 가입용 토큰의 형식 | 확인함. PyJWT로 헤더·클레임·서명을 독립 검증했고, 클레임은 backend `JwtTokenService`와 대조 |
| 시드 운영자의 비밀번호 해시 | 확인함. 같은 방식으로 만든 해시를 backend와 같은 라이브러리(spring-security-crypto 7.1.2, `defaultsForSpringSecurity_v5_8`)로 검증 |
| `docker-compose.test.yml`, `scripts/test-env.sh`, 워크플로 | **실행하지 못함.** 작성한 PC에 Docker가 없다. YAML·셸 문법만 확인. Dockerfile이 빌드 컨텍스트 밖(infra)에 있는 구성(`dockerfile: ../infra/…`)과 `--wait` 동작은 첫 Actions 실행에서 확인한다 |
| `test-data/seed.sql` | **실행하지 못함.** backend V1~V4 마이그레이션의 제약(NOT NULL, CHECK, FK)과 눈으로 대조만 했다 |
| `api-tests/test_smoke.py`, `test_event.py` | 수집만 확인(smoke 6개, 이벤트 시나리오 11개). 서비스가 없어 실제 backend에는 실행하지 못함. 이벤트 시나리오는 가짜 backend·sqlite로 연결 코드를 실행해 확인(PR 본문) |

## 후속

- frontend 추가와 Playwright 연결(ROC-73)
- backend → ai 주소 환경변수가 생기면 compose에 추가
- ai·backend에 외부 호출 mock 스위치가 생기면 compose에 반영
- 빌드 시간이 길면 Docker 빌드 캐시(`type=gha`) 또는 ECR pull로 전환
- 정기 실행(`schedule`)·병합 시 자동 실행(`repository_dispatch`)은 환경이 안정된 뒤에(test-plan 7장)
