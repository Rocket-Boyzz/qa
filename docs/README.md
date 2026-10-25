# 문서

| 파일 | 내용 | 상태 |
|---|---|---|
| `project-context.md` | 설계 문서 10개를 QA 관점으로 정리한 프로젝트 파악 메모 | 작성 |
| `rtm.csv` | 요구사항 추적 매트릭스. 요구사항 1행에 연결된 TC ID를 `;`로 구분 | 헤더만 |
| `test-plan.md` | 레포별 테스트 책임, 테스트 요구사항 전달 방식, CI·리뷰, 브랜치 단계별 검증 | 초안 |
| `requirement-review.md` | 요구사항 충돌·누락·검증 불가 항목 | 예정 |
| `release-report.md` | 릴리즈 전 테스트 결과·결함·잔여 위험 | 예정 |

## rtm.csv 컬럼

| 컬럼 | 값 |
|---|---|
| `req_id` | FR-001, AIR-005, NFR-003, AC-09 등 |
| `req_version` | 번호의 출처. `latest-cited`: 다른 문서 인용으로 확인한 최신 번호, `latest`: 결정반영본 원문으로 대조 완료 |
| `category` | 기능 / 에이전트 / 업무규칙 / 비기능 / 인수조건 / 화면상태 |
| `priority` | Must / Should / Could |
| `tc_ids` | `TC-DASH-001;TC-DASH-002` |
| `test_layer` | FE / BE / DB / AI / API / E2E (여러 개면 `;`) |
| `automation` | 자동 / 수동 / 예정 |
| `status` | 미작성 / 작성 / 통과 / 실패 / 보류 |
