# 성능 테스트

JMeter 스크립트를 둡니다. 매 PR이 아니라 주요 변경이나 릴리즈 전에 실행합니다.

## 기준 (요구사항)

- NFR-010: 대시보드 3초 이내 표시 (화면에 보일 때까지. AI 인사이트는 진행 상태 표시라 3초에서 뺀다)
- NFR-001: 조회·가상 구매 2종 이벤트 정상 수집률 99% 이상 (동시 요청 시 누락 확인)
- 동시 사용자: 5명 (2026-11-10 팀 결정, 두 측정 공통)
- NFR-002: 이벤트 누락·중복률 1% 미만

결과 파일(`*.jtl`, HTML 리포트)은 커밋하지 않습니다. 결과는 `performance/results/`, 받은 JMeter는 `performance/.jmeter/`에 생기고 둘 다 `.gitignore` 대상입니다.

## JMeter

`performance/jmeter.sh`가 **Apache JMeter 5.6.3** 공식 바이너리를 처음 한 번 `performance/.jmeter/`에 받고(Apache CDN, 없으면 archive.apache.org) SHA-512를 확인한 뒤, 받은 인자를 그대로 `bin/jmeter`에 넘깁니다. 전역 설치(brew 등)는 하지 않습니다.

- 필요한 것: Java 8 이상(`java -version`), `curl`, `shasum`
- 버전을 바꾸려면 스크립트의 `VERSION`·`SHA512`를 함께 바꿉니다(SHA-512는 `https://archive.apache.org/dist/jmeter/binaries/apache-jmeter-<버전>.tgz.sha512`).
- 화면으로 테스트 계획을 열려면 `performance/jmeter.sh -t performance/dashboard_metrics.jmx`(GUI)입니다. 측정은 항상 `-n`(GUI 없이)으로 합니다.

## 테스트 케이스

성능 TC는 `.feature` 대신 이 표로 씁니다(`test-cases/README.md` "BDD 형식이 맞지 않는 테스트"). TC ID는 `docs/rtm.csv`에 배정된 번호를 씁니다. 실행 스크립트는 TC-EVT-007이 `performance/events.sh`, TC-DASH-015가 `performance/dashboard.sh`입니다.

### TC-EVT-007 이벤트 정상 수집률 (NFR-001, P0)

| 항목 | 내용 |
|---|---|
| 대상 | 상세 조회: `POST /api/v1/events`(product_view). 가상 구매: `POST /api/v1/virtual-orders`. 가상 구매 이벤트는 브라우저가 보낼 수 없고 가상 주문이 같은 트랜잭션에서 기록한다(ADR-028, TC-EVT-001) |
| 측정 조건 | 진열 상품 3개, 소비자 5명이 동시에 각자 100번 반복한다. 한 번 반복 = 무작위 상품 하나에 상세 조회 이벤트 1건(묶음에 1건, 새 이벤트 ID) + 같은 상품 바로 구매 1건(수량 1, 새 Idempotency-Key). 대기 시간 없이 보낸다. 합계 조회 500건·구매 500건 |
| 기준값 | 저장된 건수 ÷ 보낸 건수 ≥ 99% (조회·가상 구매 각각) |
| 측정 방법 | JMeter가 보낸 이벤트 ID와 받은 주문 ID를 jtl에 남기고, 실행 뒤 DB `behaviorEvent`와 대조한다. 조회는 같은 ID의 product_view 행, 구매는 이번에 만든 소비자들의 virtual_purchase 행을 센다. 성공 응답인데 저장되지 않은 건과, 오류로 응답한 건(상태 코드별)을 나눠 적는다 |
| 기대값 재계산 | 보낸 건수는 jtl의 `event-view`·`order` 줄 수다. `results/events.jtl`의 `eventId`와 `behaviorEvent.id`, `orderId`와 `behaviorEvent."virtualOrderId"`를 대조하면 손으로 다시 셀 수 있다 |

- 메모: 동시 사용자 5명은 2026-11-10 팀 결정이다. 1명당 100번 반복·대기 없음은 QA가 정한 기본값이다(요구사항에 숫자가 없다). 팀이 1명당 요청 수·지속 시간을 정하면 측정 조건에 적는다
- 메모: 구매가 조회마다 1건이라 실제 전환율보다 훨씬 많다. 구매는 주문 저장과 이벤트 기록이 한 트랜잭션이라 수집률을 보려면 주문 요청이 많을수록 좋다고 봤다
- 메모: 프론트의 재시도·임시 큐(QA-04, TC-EVT-006)를 거친 수집률인지, 서버가 받은 요청 기준인지 팀 확인 필요. 이 표는 서버가 받은 요청 기준이다

#### 실행

테스트 환경이 떠 있어야 합니다(`scripts/test-env.sh up`). DB를 직접 읽으므로 dev 서버에는 쓰지 않습니다. 처음 한 번 `.venv`(api-tests 의존성)가 필요합니다.

```bash
performance/events.sh   # 준비(새 기업·상품 3개·소비자 5명) → JMeter 동시 전송(약 5초) → DB 대조. 하나라도 99% 미만이면 종료 코드 1
```

| 환경변수 | 내용 | 기본값 |
|---|---|---|
| `CONSUMERS`, `PRODUCTS`, `LOOPS` | 동시 소비자 수(= JMeter 스레드 수), 진열 상품 수, 소비자 1명의 반복 | 5, 3, 100 |
| `PYTHON`, `BACKEND_URL`, `PG*` | api-tests 의존성이 있는 파이썬, backend·DB 주소(`api-tests/support.py`와 같다) | `.venv/bin/python`, 테스트 환경 기본값 |

- 매번 새 소비자를 만든다. 구매는 소비자 기준으로 세므로 이전 실행의 주문이 섞이지 않는다.
- 결과: `performance/results/events.jtl`(요청마다 한 줄, `eventId`·`orderId` 열 포함), 준비한 값 `events.properties`, JMeter 로그 `jmeter.log`.

#### 결과 (2026-11-12, 로컬)

환경: MacBook(Apple M2), OrbStack Docker, 테스트 환경 `docker-compose.test.yml`(backend는 옆 폴더 develop `d27eddc`로 2026-11-12 10:31에 빌드한 이미지). JMeter 5.6.3(Java 18). 같은 환경을 다른 작업도 쓰고 있었다.

| 종류 | 보냄 | 저장 | 성공 응답인데 저장 안 됨 | 오류 응답 | 수집률 | 99% |
|---|---|---|---|---|---|---|
| 상세 조회(product_view) | 500 | 500 | 0 | 0 | 100.00% | 통과 |
| 가상 구매(virtual_purchase) | 500 | 500 | 0 | 0 | 100.00% | 통과 |

판정: **통과**. 1,000건을 약 4초에 보냈다(초당 약 260건, 평균 응답 15 ms, 최대 303 ms).

- 판정이 실제로 실패하는지 확인했다: jtl의 이벤트 ID 10개를 없는 값으로 바꾸면 조회가 490/500(98.00%)으로 실패하고 종료 코드 1이다.
- 로컬 Docker라 네트워크 왕복이 거의 없다. 운영의 수집률로 쓰지 말고 "동시 5명이 쉬지 않고 보내도 서버가 받은 요청은 빠짐없이 저장한다"는 근거로만 쓴다.


### TC-DASH-015 대시보드 표시 시간 (NFR-010, P2)

| 항목 | 내용 |
|---|---|
| 대상 | API `GET /api/v1/company/products/{productId}/metrics`(기업 토큰, `unit=day`·`week`, 기간은 생략 = 운영 기간 전체). 화면 `/biz/admin?tab=dashboard`(SCR-023 수요 검증 대시보드) |
| 기준 데이터 | 진열 상품 하나, 운영 29일(진열일 = 오늘 − 28일). 고유 조회자 1,000명(연령대 5 × 성별 2 칸에 100명씩), 노출 1,000건, 조회 3,000건, 가상 구매자 150명·구매 150건(전환율 15%). 이벤트 합계 4,150건 |
| 측정 조건 | 워밍업: 1명이 일·주 각 10번(집계에서 뺀다). 측정: 동시 5명이 일·주를 번갈아 각 20번(일·주 각 100건). 비교용으로 동시 1명 같은 반복. 화면: 회차마다 새 브라우저 컨텍스트(빈 캐시, 첫 방문)로 10회 |
| 기준값 | 화면 표시 시간 3초 이내(2026-11-10 팀 결정). API 응답 시간은 화면 시간 안에 들어가므로 참고로 함께 잰다 |
| 측정 방법 | API는 JMeter로 응답 시간 분포(평균·90%·최대)를 남긴다. 화면은 Playwright로 페이지 열기 시작부터 핵심 지표 카드와 추이·고객군 패널 제목이 모두 보일 때까지 잰다(로그인 API는 시간에 넣지 않고, 세션 복원·상품 목록·지표 조회·그리기는 넣는다) |
| 기대값 재계산 | 준비 스크립트가 만든 이벤트는 소비자 번호 i로 정해진다(아래). 만든 뒤 metrics `core`가 조회 3,000·구매 150·고유 조회자 1,000·고유 구매자 150인지 확인하고, 다르면 측정 전에 멈춘다 |

기준 데이터와 측정 조건을 이렇게 정한 근거(요구사항에 숫자가 없다. NFR-010은 "3초 이내"만 있다):

- 상품당 조회자: 베타 목표가 "상품당 고유 조회자 100명+"(`docs/project-context.md` 10장)라 그 10배인 1,000명으로 여유를 둔다. 조회 수는 1명이 1~5번(평균 3번) 본다고 보고 3,000건, 전환율은 TC-DASH-004 예시와 같은 15%다.
- 운영 기간: 4주 추이가 그려지게 28일 전 진열(오늘 포함 29일, 주별 5칸·일별 29칸). 일별은 칸이 많아 주별보다 무겁다.
- 동시 조회 5명: 베타 목표 "카테고리별 테스트 상품 10개+", "기업 실무자 3명 이상"으로 보면 같은 시각 대시보드를 여는 기업은 몇 곳이다. 같은 상품 하나를 5명이 동시에 보는 것으로 잡았다(가장 무거운 같은 쿼리가 겹치는 경우).
- 워밍업: backend JVM·DB 캐시가 처음 몇 번만 느린 것을 빼려고 넣는다. 화면은 사용자가 처음 여는 경우가 기준이라 캐시를 비운다.
- 동시 5명과 "3초는 화면에 보일 때까지"는 2026-11-10 팀 결정이다. AI 인사이트 탭은 3초에 넣지 않는다(진행 상태 표시, 아래 메모).
- 메모: 1,000명·29일은 QA가 정한 기본값이다
- 메모: 카테고리 비교(`proposed`)는 같은 세부 카테고리(시드 9003)의 다른 상품 이벤트도 읽는다. 테스트 환경에서는 다른 테스트가 만든 상품이 같은 카테고리에 쌓여 그만큼 더 읽는다(2026-11-10 측정 때 다른 테스트 상품 조회자 합 5,351명)
- 메모: NFR-010의 "AI 인사이트는 진행 상태를 표시한다"는 TC-AI-001·002(`test-cases/ai-insight.feature`)가 확인한다

소비자 i(0부터)의 이벤트(`dashboard_prepare.py`):

| 무엇 | 규칙 | 1,000명일 때 |
|---|---|---|
| 연령대·성별 | `["10대","20대","30대","40대","50대+"][i % 5]`, `["여","남"][(i // 5) % 2]` | 10칸 × 100명 |
| 노출 | 진열일 + (i % 28)일 10:59 KST에 1건 | 1,000건 |
| 조회 | 그날 11:00부터 10분 간격으로 1 + (i // 10) % 5건 | 1~5건이 200명씩 = 3,000건 |
| 가상 구매 | i % 20 < 3이면 첫 조회 2시간 뒤 1건 | 150명·150건 |

데이터는 API로 만든다(기업 가입 → 상품 등록·진열 요청 → 운영자 승인 → 소비자 가입 → `POST /events` → `POST /virtual-orders`). API로 맞출 수 없는 두 가지만 `api-tests/test_dashboard.py`와 같이 DB에서 고친다: 상품 진열일(`product.listedAt`, 승인한 날이 된다)과 가상 주문이 만든 구매 이벤트의 `occurredAt`(서버 현재 시각이 된다).

#### 실행

테스트 환경이 떠 있어야 합니다(`scripts/test-env.sh up`, [`docs/test-env.md`](../docs/test-env.md)). 처음 한 번 `.venv`(api-tests 의존성)와 `cd e2e && npm ci && npx playwright install chromium`이 필요합니다.

```bash
performance/dashboard.sh prepare   # 기준 데이터(약 10초) → performance/results/dashboard.properties
performance/dashboard.sh api       # 토큰 새로 받기 → JMeter 워밍업·측정(약 10초) → 일·주별 평균·90%·최대 출력
performance/dashboard.sh render    # 화면 표시 시간 10회
performance/dashboard.sh all       # 위 셋을 차례로
```

| 환경변수·옵션 | 내용 | 기본값 |
|---|---|---|
| `THREADS`, `LOOPS`, `WARMUP_LOOPS` | 동시 조회 수, 한 명의 반복(일·주 1쌍이 1번), 워밍업 반복 | 5, 20, 10 |
| `RUNS`, `FRONTEND_URL` | 화면 측정 횟수, frontend 주소 | 10, `http://localhost:3000` |
| `PYTHON`, `NODE_PATH` | api-tests 의존성이 있는 파이썬, `@playwright/test`가 있는 폴더 | `.venv/bin/python`, `e2e/node_modules` |
| `dashboard_prepare.py --viewers N --days D` | 고유 조회자 수, 진열일이 며칠 전인가 | 1000, 28 |
| `BACKEND_URL`, `PG*` | backend·DB 주소(`api-tests/support.py`와 같다) | 테스트 환경 기본값 |

- `prepare`는 실행할 때마다 새 기업·상품·소비자를 만든다. `api`·`render`는 속성 파일의 상품을 다시 쓰므로 데이터를 다시 만들 필요가 없다. 기업 토큰은 30분짜리라 `api`가 매번 새로 받는다(`dashboard_prepare.py --login`).
- 결과: `performance/results/dashboard.jtl`(워밍업을 뺀 표본), `dashboard-all.jtl`(전체), HTML 리포트 `dashboard-report/index.html`, JMeter 로그 `jmeter.log`.
- JMeter 5.6.3의 리포트 표본 필터(`jmeter.reportgenerator.sample_filter`)는 리포트 생성 중 NullPointerException이 나서, 워밍업 줄을 `grep`으로 뺀 jtl로 리포트를 만든다(`-g`).

#### 결과 (2026-11-10, 로컬)

환경: MacBook(Apple M2, 8코어, 8GB), OrbStack Docker 29.8.2(할당 8코어·약 4GB), 테스트 환경 `docker-compose.test.yml`(backend develop `97bb3ac`, frontend는 옆 폴더 체크아웃 `test/ROC-66` `a3c8409`로 빌드한 것). JMeter 5.6.3(Java 18), Playwright 1.64.1 Chromium. 측정 중 다른 에이전트가 같은 환경에서 API 테스트를 돌리고 있었다.

| 측정 | 표본 | 오류 | 평균 | 90% | 최대 | 3초 |
|---|---|---|---|---|---|---|
| API `unit=day`, 동시 5명 | 100 | 0 | 201 ms | 225 ms | 255 ms | 통과 |
| API `unit=week`, 동시 5명 | 100 | 0 | 83 ms | 97 ms | 134 ms | 통과 |
| API `unit=day`, 동시 1명 | 20 | 0 | 170 ms | 210 ms | 312 ms | 통과 |
| API `unit=week`, 동시 1명 | 20 | 0 | 65 ms | 78 ms | 115 ms | 통과 |
| 화면 표시(주별 기본, 빈 캐시) | 10 | 0 | 237 ms | 301 ms | 361 ms(최소 179 ms) | 통과 |

판정: **통과**. 가장 느린 값(화면 361 ms)도 3초의 약 12%다.

- 로컬 Docker(맥)는 운영(AWS, CloudFront → backend, 관리형 DB)과 다르다. 네트워크 왕복이 거의 없고 DB가 같은 기계에 있으며, 데이터는 상품 하나에 4,150건뿐이다. 운영의 절대값으로 쓰지 말고 "이 데이터·동시 조회에서 3초까지 여유가 크다"는 근거로만 쓴다. dev 환경 측정은 하지 않았다.
- 화면 측정에 쓴 frontend 빌드에는 develop에 있는 핵심 퍼널·가격 위치 패널이 없었다. 둘 다 같은 지표 응답으로 같은 렌더에서 그려 추가 API 호출이 없으므로 시간 차이는 작다고 보지만, develop 빌드로 다시 재 확인한다.

## 레포별·연결점별 지표

성능 TC 2개와 별개로, Test env·Test dev가 실행할 때마다 infra·backend·frontend·AI와 그 사이 연결점의 기본 지표를 한 표로 실행 요약에 붙인다(`scripts/metrics_summary.py`). 테스트(api-tests·E2E)가 만든 요청을 그대로 재므로 따로 부하를 주지 않는다. 표 아래에는 비기능 요구사항(NFR) 12개마다 계층(레포)·이번 실행 TC 결과·RTM 상태가 붙는다.

요구사항에 기준값이 없는 지표는 값만 남기고 판정하지 않는다(기준값은 `docs/project-context.md` 13장의 질문). 판정하는 기준은 모두 이미 있는 팀 결정·설정에서 가져왔다. 보고만 하므로 이 단계는 실패하지 않는다. 못 잰 줄은 "측정 못 함: 이유"로 남는다.

| 대상 | 지표 | 로컬(Test env) | dev(Test dev) | 기준(출처) |
|---|---|---|---|---|
| infra | 최대 메모리·CPU | 컨테이너별 최대 메모리·CPU 사용 시간(기동 이후): 컨테이너 안 `/sys/fs/cgroup/memory.peak`·`cpu.stat` | 서버별(backend·ai) 최대 메모리·스왑, CPU 평균·최대(1분 평균): dev Prometheus의 node_exporter | 미정 |
| infra | 이미지 크기 | `docker compose images` | 건너뜀 | 미정 |
| infra | 헬스체크 10회 평균·최대·성공 수 | backend `/actuator/health`, AI `/health` | backend만(CloudFront 경유) | 미정 |
| backend | API 응답 p95·평균·최대, p95 느린 API 5개, 4xx·5xx 수(클라이언트 측) | api-tests가 남긴 `http.jsonl` | 같음 | p95 3초(backend SLO 버킷·NFR-010). 4xx·5xx는 의도한 오류 응답이 섞여 판정 안 함 |
| backend | 서버 측 평균 응답, 3초 이내 비율, 5xx 수(`/actuator` 제외) | `/actuator/prometheus`의 `http_server_requests_seconds_*` | dev Prometheus(같은 지표, 실행 시간대 증가분) | 3초 이내 100% |
| backend→DB | 커넥션 획득 평균·타임아웃 수 | `hikaricp_connections_acquire_seconds_*`, `hikaricp_connections_timeout_total` | dev Prometheus | 타임아웃 0건 |
| frontend | TTFB·DOMContentLoaded·load·LCP 중앙값·최대, LCP 느린 화면 5개 | E2E가 남긴 `web.jsonl`(`page.goto`로 연 화면마다) | 같음 | 미정(대시보드는 NFR-010 3초) |
| frontend | 첫 화면 JS·CSS 크기(압축 전) | `FRONTEND_URL/`이 부르는 `/assets/*.js·css` 합 | 같음 | 미정 |
| frontend→backend | 브라우저가 부른 `/api/` 응답 p95·느린 API 5개·4xx·5xx | E2E가 남긴 `web.jsonl` | 같음 | p95 3초 |
| backend→AI | AI가 받은 요청 수·5xx, 작업 종류별 건수·실패·평균·p95 | AI `/metrics`의 `http_requests_total`, `ai_jobs_total`, `ai_job_duration_seconds` | dev Prometheus(실제 LLM) | 작업 실패율 20% 미만(infra dev 알림 규칙) |
| ai | AI 응답 p95(작업 실행 시간 제외) | AI `/metrics`의 `http_request_duration_seconds` | dev Prometheus | 미정 |
| AI→LLM | 최신 평가의 결과와 LLM 호출 수·토큰·비용·소요 시간 | ai 레포 `docs/eval/insight-<날짜>.json`·`register-<날짜>.json`(`AI_DIR`, 기본 `../ai`) | ai를 받지 않아 건너뜀 | NFR-004 9/10 이상·수치 100%, NFR-005 90% 이상 |

읽을 때 주의:

- 로컬 AI는 LLM mock(`LLM_MODE: mock`)이라 작업 시간에 LLM 시간이 없다. 실제 LLM 지연·비용은 AI→LLM 줄(ai 레포 오프라인 평가, 날짜·모델·커밋 표시)로 본다. 이번 실행의 측정이 아니다.
- dev Prometheus 줄은 dev backend 서버 안(127.0.0.1:9090)의 Prometheus에 AWS SSM으로 PromQL을 보내 읽는다(`scripts/dev_ssm.sh`, Test dev 지우기 단계와 같은 키·권한). 값은 Test dev가 dev backend가 뜬 것을 확인한 시각(`METRICS_SINCE`)부터 지금까지 **dev 전체**에서 늘어난 만큼이라 다른 사람의 요청도 섞인다. Prometheus가 15초마다 모으므로 마지막 몇 초는 빠질 수 있다. 실행 중에 재배포로 backend·ai가 다시 뜨면 값이 틀린다(음수 등). 그때는 다시 실행한다.
- dev Prometheus에는 컨테이너별 값이 없어(cAdvisor 없음) 서버 단위다. backend 서버에는 backend 말고도 Prometheus·Grafana·nginx가 함께 뜬다. 더 긴 기간은 infra Grafana(`deploy/dev/grafana/dashboards/api-ai.json`, `server.json`)에서 본다.
- 로컬 수치는 네트워크 왕복이 거의 없는 Docker 값이다. 운영 절대값이 아니라 실행끼리 비교하는 용도로 쓴다.
- 서버 측·Hikari·AI 수치는 컨테이너 기동 이후 누적이다. Test env는 매번 새로 띄우므로 그 실행의 테스트만 들어간다.

계산법(손으로 다시 셀 때):

- p95(`http.jsonl`·`web.jsonl`): 값을 정렬해 (n−1)×0.95번째 위치를 앞뒤 값으로 선형 보간한다(numpy 기본값과 같다). 경로의 UUID·정수 조각은 `{id}`로 묶는다.
- p95(Prometheus 히스토그램): 누적 건수가 전체의 95% 이상이 되는 첫 버킷 상한을 "≤ 0.5 s"처럼 적는다.
- 서버 측 3초 이내 비율: `le="3.0"` 버킷 건수 ÷ 전체 건수.
- dev 증가분: 지금 값 − `METRICS_SINCE` 때 값(PromQL `@`). 그 사이 처음 생긴 시계열은 지금 값 전체를 쓴다(`increase()`는 그 첫 값을 빼먹어 쓰지 않는다).

### 로컬 실행

```bash
scripts/test-env.sh up
RESULTS_DIR=$PWD/results python -m pytest api-tests -rs
(cd e2e && RESULTS_DIR=$PWD/../results npm test)
python3 scripts/metrics_summary.py results    # Markdown 표 출력
```

- `RESULTS_DIR`가 없으면 `http.jsonl`·`web.jsonl`을 남기지 않는다. 두 파일은 실행마다 새로 쓴다.
- dev 서버 값을 보려면 `TEST_TARGET=dev BACKEND_URL=<dev 주소> FRONTEND_URL=<dev 주소>`로 테스트와 스크립트를 실행한다. dev Prometheus 줄은 aws CLI와 `BACKEND_INSTANCE_ID`·AWS 키가 있어야 하고, 시작 시각 `METRICS_SINCE`(epoch 초)를 주지 않으면 최근 1시간 값이다.
- Test env 입력 `performance`를 켜면 지표 표 뒤에 성능 TC 2개(`events.sh`, `dashboard.sh all`)도 재고 결과 줄을 붙인다(지표 표에 그 부하는 섞이지 않는다).
