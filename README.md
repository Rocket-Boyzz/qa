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

## 구조

```
qa/
├── docs/            # 프로젝트 파악, 테스트 계획, RTM, 요구사항 리뷰, 품질 보고서
├── test-cases/      # 기능 영역별 테스트 케이스 (Markdown)
├── api-tests/       # 서비스 간 API 통합 테스트 (pytest)
├── e2e/             # 사용자 흐름 E2E 테스트 (Playwright)
├── postman/         # 탐색·수동 API 테스트용 Postman 컬렉션
├── performance/     # 부하 테스트 (JMeter)
├── test-data/       # 테스트 데이터·시나리오 fixture (seed.sql)
├── scripts/         # 테스트 환경 띄우기·내리기
└── docker-compose.test.yml   # QA 테스트 환경(postgres·ai·backend)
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
- [ ] E2E·API 테스트 환경 구성과 CI 연결
