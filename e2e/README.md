# E2E 테스트

Playwright로 사용자가 처음부터 끝까지 과업을 완료하는지 검증합니다. 대표 흐름만 두고, 입력값 조합이나 세부 규칙은 하위 계층 테스트에서 다룹니다.

## 대표 흐름 (초안)

1. 기업 상품 등록 → 진열 요청 → 운영자 승인 → 소비자 목록 노출
2. 소비자 가입(연령대·성별) → 장보기 → 상세 → 장바구니 → 가상 결제 → 주문 내역
3. 소비자 반응 발생 → 기업 대시보드 지표 확인 → AI 인사이트 생성
4. 운영자 반려 → 기업 수정·재요청
5. 권한 없는 화면 접근 → 접근 권한 없음(SCR-034)

## 실행 방식

**Playwright + playwright-bdd**(ADR-024)로 `test-cases/*.feature` 원본의 `@E2E` 시나리오를 **복사 없이 그대로** 읽어 실행합니다. 시나리오 문장은 고치지 않고, 연결 코드(`steps/`)만 씁니다.

```bash
scripts/test-env.sh up                                   # frontend·backend·ai·db (docs/test-env.md)
cd e2e && npm ci && npx playwright install chromium      # 처음 한 번
npm test                                                 # bddgen(.features-gen 생성) + playwright test
npx playwright show-report                               # HTML 리포트
```

| 환경변수 | 내용 | 기본값 |
|---|---|---|
| `FRONTEND_URL` | 접속할 frontend 주소(nginx가 `/api`를 backend로 넘김) | `http://localhost:3000` |
| `FRONTEND_FEATURES_DIR` | skip 판단에 쓰는 frontend 복사본 `.feature` 폴더 | `../../frontend/src/features` |
| `JWT_SECRET`, `OPERATOR_PASSWORD` | 가입용 토큰 서명 키·시드 운영자 비밀번호(api-tests와 같음) | 테스트 환경 더미 기본값 |
| `OPERATOR_LOGIN_ID` | 시드 운영자 아이디 | `qa_operator` |
| `E2E_TIMEOUT_MS` | 시나리오 하나의 시간 상한. dev 서버(실제 LLM)는 워크플로가 늘린다 | `30000` |
| `RESULTS_DIR` | 있으면 결과를 `e2e.json`으로 남긴다(`scripts/results_summary.py`가 TC별 표로 바꿈) | 없음 |

| 파일 | 내용 |
|---|---|
| `playwright.config.ts` | `@E2E`만 선택, 연결 코드 없는 시나리오는 실행 시 실패(단 skip 대상 제외), 실패 시 trace·스크린샷 |
| `fixtures.ts` | frontend 복사본 기준 skip 규칙 |
| `support.ts` | 가입용 토큰 서명, 역할별 계정 만들기·로그인(API) — `api-tests/support.py`를 옮긴 것 |
| `steps/steps.ts` | TC-AUTH-006, TC-SHOP-013·014·016, TC-DASH-016, TC-AI-016 연결 코드 |

### skip 규칙

아래 시나리오는 실패가 아니라 **skip**입니다(`api-tests`와 같은 판단).

- frontend 복사본(같은 파일 이름)에 같은 이름의 시나리오가 없거나 `@todo`가 붙은 것: 아직 구현 전. 복사본 폴더가 없으면 모두 실행합니다.

반대로 frontend 복사본에서 `@todo`가 없는(frontend가 구현한) 시나리오에 연결 코드(`steps/`)가 없으면 **실패**합니다(`missingSteps: 'fail-on-run'`). QA 연결 코드가 빠졌다는 신호입니다.

### 로그인과 데이터

UI로 로그인하지 않습니다. 소비자는 `api-tests`처럼 가입용 토큰을 서명해 가입 API로, 기업은 가입·로그인 API로, 운영자는 시드 계정(`qa_operator`) 로그인 API로 로그인합니다. 응답의 refreshToken 쿠키가 브라우저에 남고 앱이 그 쿠키로 로그인 상태를 되살립니다. UI 로그인은 대표 흐름이 꼭 필요할 때만 씁니다. 상품은 시드 `QA 샘플 상품 A`(3,000원)를 씁니다.

### 구현된 시나리오

TC-AUTH-006(역할별 화면 접근 7행), TC-SHOP-016(가상 구매 → 주문 완료 화면 "실제 지출 0원"). 그 밖의 `@E2E`(TC-REG-006·007, TC-SHOP-012, TC-DASH-004)는 연결 코드와 frontend 구현이 생기면 추가합니다.

CI는 `.github/workflows/test-env.yml`(수동 실행)이 `api-tests` 뒤에 실행하고, 실패하면 Playwright 리포트·스크린샷·trace를 artifact `playwright-report`로 올립니다.
