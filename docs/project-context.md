# 내일의 장 — 프로젝트 파악 메모 (QA 관점)

## 0. 받은 자료 (10개)
| 번호 | 자료 | 형식 | 비고 |
|---|---|---|---|
| 01 1-1 | 기획서 | docx | 지표 설계·데이터/API 진단·필수/확장 기능·성공 기준·역할·주차별 일정 |
| 01 1-2 | 요구사항 정의서 | xlsx | **구버전 번호 체계** (FR-001-036, AIR-001-013, AC-01-12, UI-001-017) |
| 01 1-3 | 서비스 플로우 | html | 대표 시나리오, 시퀀스, 예외 흐름(이벤트 저장 실패 포함) |
| 02 2-1 | 시스템 아키텍처 | docx | AWS 배포, 저장소 역할, 보안 경계 |
| 02 2-2 | 데이터 스키마 | html | PostgreSQL 17, 표 15개, 컬럼 121개, CHECK 제약 포함 |
| 02 2-3 | AI 에이전트 구성도 | docx | 에이전트 4개, 도구 9개, 실패 처리 |
| 02 2-4 | MVP 정의서 | docx | 가설, Must/Should/Out, 검증 기준 |
| 02 2-5 | AI 서버 API 명세서 | html | 2026-10-21 초안, 작성 문주현 |
| 03 | 화면 흐름도·주요 UI | html | SCR-001-034 |
| 04 | 발표자료 | pptx | 18장 |

**아직 없는 것**: 요구사항 정의서 최신본(정합성·결정 반영본), 백엔드 API 명세서, 이벤트 정의서, 대시보드 지표 정의서, `schema.sql` 원본 (`docs/erd-schema-test` 브랜치에 있다고 함)

## 1. 서비스 한 줄
출시 전 신제품을 가상 쇼핑몰에 진열하고 소비자의 조회·가상 구매 행동을 집계해 기업에 대시보드 + AI 인사이트로 제공하는 **기업용 신제품 수요 검증 테스트베드**.
- 고객 = 기업(B2B), 소비자 = 데이터 제공자, 운영자 = 진열 승인·반려
- "쇼핑몰은 수단, 가치는 분석" → 수집·집계 정확성이 품질의 핵심
- MVP는 식품 5개 카테고리, 낱개 상품만, 테스트 상품은 브랜드명 비표시

## 2. 팀 역할 (기획서)
| 이름 | 역할 |
|---|---|
| 강태훈 | 기획, 프론트 |
| 문주현 | 백엔드, DevOps (AI 서버 API 명세 작성) |
| 박태정 | Agent 설계, QA/테스트 |
| 안주현 | 백엔드, 데이터/DB |
| 조승현 | 기획, 데이터/DB |

## 3. 일정 (6주)
1주 주제·데이터 실현성 → 2주 인터뷰, 지표·이벤트·인수조건, 화면 설계 → 3주 데이터 수집·DB, 소비자 채널·회원 → 3-4주 대시보드(**패턴별 시나리오 테스트 데이터 생성과 수치 검증**) → 4주 AI 에이전트 + 인수조건 검증 → 4-5주 Should → 5주 베타(방문자 200명) → 6주 결과 분석·발표

## 4. 기술 구성
| 영역 | 스택 |
|---|---|
| Frontend | React 18 · TypeScript · Tailwind · Vite (반응형, S3+CloudFront 정적 호스팅) |
| Backend | Spring Boot (`/api/v1`), OAuth 2.0(카카오·네이버·Google) + JWT(세션 없음, 로그아웃·정지 토큰도 만료까지 유효) |
| AI 서버 | FastAPI + LangGraph · LangChain · LiteLLM · Pydantic (`/ai/v1`, 내부망, 백엔드만 호출) |
| DB | PostgreSQL 17 (RDS) |
| 기타 | S3(이미지), Redis/ElastiCache(캐시·AI 작업 상태, 원본 아님), LangSmith 또는 Langfuse |
| 배포 | Route 53 → CloudFront·S3 → EC2 Docker(Spring Boot, FastAPI) → RDS·ElastiCache·S3 (ASG·NAT·Multi-AZ는 제안 단계) |
| 외부 | 네이버 쇼핑인사이트(상대 지표, 키워드 그룹 최대 5개), 외부 LLM API, 국세청 API(Should) |

## 5. 핵심 흐름
1. **기업**: 가입(회사명·사업자번호 10자리 형식·중복 확인, 아이디/비밀번호) → 상품 생성 도우미
   - "아이디어 분석부터": 한 줄 소개 → 카테고리 분류 + 키워드 + 네이버 트렌드, 서버가 가격 참고 정보 첨부. 결과는 localStorage
   - "바로 만들기": 1차 생략
   - 합류: 상품 페이지 작성 → 설명 초안 AI → 금지어 검사 → 최종 미리보기·기업 확인 → 진열 요청
2. **운영자**: 승인 시 `product` 행 생성·진열 / 반려(사유 필수) → 기업 수정·재요청
3. **소비자**: 소셜 가입, 연령대(6구간)·성별 필수 → 장보기 → 상세 → 장바구니(localStorage) 또는 바로 구매 → 가상 결제(실지출 0원) → 주문 내역
4. **기업 분석**: 자사 상품·기간(일/주) → 대시보드 → AI 인사이트 7항목

## 6. 데이터 스키마 핵심 (QA 테스트 오라클)
- 표 15개: consumer, consumerIdentity, company, operator / category, product, categoryPriceStat, productImage / productDraft, productRevision, productCheck, productReview / virtualOrder, virtualOrderItem / behaviorEvent
- 이름 camelCase, 표 단수형, 상태값 snake_case
- **behaviorEvent**: id = 클라이언트 생성 uuid(같은 id 재전송은 무시), eventType ∈ impression·product_view·cart_add·virtual_purchase, consumerId 필수(로그인 필수, 기업·운영자 행동 기록 안 함), ageGroup·gender는 서버가 프로필에서 채움, quantity·virtualOrderId는 구매일 때만, occurredAt(브라우저)·receivedAt(서버). 추가만, 수정 없음
- **전환율** = 고유 구매자 ÷ 고유 조회자 (반복 구매 수와 무관). 노출 대비 조회율 = 고유 조회자 ÷ 고유 노출자 (Should)
- 스키마 문서 검증 예: 노출 100명 → 조회 40명 → 구매 15명이면 조회율 40%, 전환율 37.5%(반복 구매 18건 무관), 같은 id 재전송 0건
- **소표본** = 고유 조회자 30명 미만 (제안값)
- Asia/Seoul 기준, 주는 월요일 시작
- 상태값: productDraft `draft·pending·approved·rejected`, productReview `pending·approved·rejected`(reason은 rejected일 때만, CHECK), product `listed·hidden`, productType `existing·upcoming`, company `active·suspended`, consumer `active·withdrawn`
- 제약: bizRegNo `^[0-9]{10}$` UK, product.price > 0, productRevision.price ≥ 100, keywords ≤ 10개, quantity 1-99, 이미지 jpeg/png/webp, 카테고리 depth 1-3
- 규칙: 기존 상품은 기업 연결 불가, 승인 대기는 등록 건당 1개, 제출은 최신 수정본의 최신 검사가 pass일 때만, 승인된 등록 건은 수정본 추가 불가(진열 중 수정 없음), 기업은 승인 없이 상품 내리기 가능, 탈퇴 소비자 행은 삭제 안 함
- AI 결과(초안·인사이트)는 DB에 저장 안 함. 기업이 고친 최종본만 productRevision에
- 스키마 문서에 이미 **PGlite로 시나리오 27개 통과** 기록이 있음 → 백엔드 DB 테스트의 출발점으로 활용 가능
- 가상 주문: purchasePath `cart·direct`, virtualOrderItem에 주문 당시 상품명·가격 스냅샷
- 쓰기 중복 방지: Idempotency-Key(가상 주문, 진열 요청)

## 7. 이벤트 저장 실패 처리 (서비스 플로우 4-4)
- 전송 실패: 최대 3회 재시도 → 실패 시 임시 큐 저장 후 재전송
- DB 저장 실패: 실패 로그 + 재처리 대상, 지속 실패 시 운영자 확인
- 중복: 이벤트 ID 기준 무시, 기존 데이터 유지
- 사용자 화면은 모든 경우 정상 흐름 유지

## 8. AI 서버 (에이전트 4개, 그래프 3개)
| API | 그래프 | 주요 오류 코드 |
|---|---|---|
| `POST /idea-analyses` (202 + jobId) | 1차: 입력 검증 → 분류 → 키워드 1-3개 → 네이버 트렌드 | 400 ONE_LINER_REQUIRED, 422 CATEGORY_UNMAPPED, 502 TREND_API_FAILED, 503 AI_UNAVAILABLE / AI_BUDGET_EXCEEDED |
| `POST /intro-drafts` | 2차: 입력 검증 → 설명 초안 → 금지어 + unknownNumbers | 400 REQUIRED_FIELD_MISSING, 503 |
| `POST /insights` | 집계 조회 → 7항목 → schema·numbers·bannedPhrases·smallSample → 실패 시 재생성 | 400 INVALID_RANGE, 422 NO_DATA, 422 INSIGHT_VALIDATION_FAILED, 503 |
| `GET /jobs/{jobId}` | CREATED·RUNNING·COMPLETED·FAILED | 404 JOB_NOT_FOUND |

- 재시도: 최초 포함 최대 3번. 금지어가 걸린 초안은 재생성하지 않고 기업이 수정
- 트렌드 status ok/no_data/failed, 실패 키워드에 수치 없음, 하나의 점수로 합치지 않음, naverCategoryCode 없으면 NO_CATEGORY_CODE
- 인사이트 7항목: summary, evidence[{metric,value}], target, improve, limit, risk, next
- 금지 표현 예: 적정가는, 성공을 보장, 반드시 성공, 확실히 팔, 구매력이 높/낮
- 금지어(브랜드) 예: 농심, 오뚜기, 삼양, CJ, 비비고, 신라면, 불닭, 햇반 …
- 프롬프트 인젝션 방어: `<입력>` 태그 + "지시 따르지 않음"
- 공통 오류 형식 `{ error: { code, message, requestId, details{traceId,…} } }`, X-Request-Id 전파
- 상태 코드: 400 입력, 401 인증, 403 타 역할·타 기업, 404 없음·내린 상품, 409 중복·상태 불일치, 422 처리 불가, 429, 500, 502 외부, 503 LLM·예산, 504

## 9. 화면 (SCR-001 - SCR-034)
- 공통: 001 랜딩, 002 소비자 로그인, 003 소셜 모의 인증, 004 추가 정보, 034 접근 권한 없음
- 소비자: 005 홈, 006 장보기, 007 상세, 008 장바구니·009 결제·010 완료(모달), 011 마이페이지, 012 구매 후 반응(Should), 013 후기(PoC 전용)
- 기업: 014 로그인, 015 가입, 016 상품·진열 관리, 017/018 사전 분석, 019 상품 작성, 020 최종 미리보기, 021 요청 완료, 022 반려 수정·재요청, 023 대시보드·AI 인사이트
- 운영자: 024 로그인, 025 요청 목록, 026 요청 상세 (027-031 PoC 전용)
- 화면 상태 정의 UI-001-017 (구버전 요구사항 시트): 빈 상태 문구 등 → 프론트·E2E 검증 항목으로 사용 가능

## 10. 성공 기준 (기획서·MVP·NFR)
| 항목 | 목표 |
|---|---|
| 이벤트 수집률 | ≥ 99% |
| 누락·중복률 | < 1% |
| 지표 정확도 | 원천 재계산과 100% 일치 |
| AI 인용 수치 일치율 | 100%, 검증 시나리오 10종 중 9종 이상 핵심 패턴 식별 |
| AI 등록 정확도 | 30건 중 90% 이상 필수 항목 충족 |
| 대시보드 응답 | 3초 이내 (NFR-010) |
| 반응형·접근성 | 360px에서 소비자 핵심 흐름, 키보드 포커스·레이블·차트 수치 텍스트 |
| 베타 | 방문자 200명, 카테고리별 테스트 상품 10개+, 상품당 고유 조회자 100명+ |
| 기업 평가 | 실무자 3명 이상, 2명 이상 활용 의향 |

## 11. 요구사항 번호 체계 불일치 ⚠️
문서마다 다른 버전의 번호를 씀. RTM 작성 전에 반드시 기준 버전을 정해야 함.
| 내용 | 구버전 xlsx (01 1-2) | 서비스 플로우·스키마·AI API 명세 (최신 추정) |
|---|---|---|
| 인사이트 7항목 | FR-032 | FR-045 |
| 이벤트·대시보드 | FR-020-030 | FR-031-040 (스키마), FR-023-045 (플로우) |
| 가상 결제 | FR-018 | FR-027 |
| 재시도 실패 | AIR-013 | AIR-015, 운영자 알림 AIR-016 |
| AI 인용 수치 AC | AC-07 | AC-11 |
| 타 기업 차단 AC | AC-09 | AC-10 |
| 전환율 AC | AC-05 | AC-09 |

구버전 xlsx와 최신 결정의 **내용 차이**도 있음:
- xlsx: 장바구니 전환율을 대시보드에 표시(FR-024·025, AC-05 장바구니 전환율 20%) ↔ 최신: 장바구니는 기록만, 지표·AI 미사용
- xlsx: 1차 입력 = 아이디어·특징·원가·예상 가격(FR-005, AC-01) ↔ 최신: 한 줄 소개만
- xlsx: 기존 상품 네이버 쇼핑 검색 API(FR-013) vs 크롤링(BR-004) 미정
- xlsx: 진열 확정 주체 "기업 또는 운영자" vs "기업과 운영자" 미정
- xlsx 요구사항 시트의 담당·진행률·상태 칸이 비어 있음 → Jira로 관리 예정

## 12. QA 우선 검증 포인트 (초안)
- P0 이벤트 중복 저장 방지 · 전환율 정확성 · 기업 간 데이터 차단(403) · 미승인 상품 비노출·이벤트 미수집
- P0 AI 인사이트 4가지 검사 + 3회 실패 처리
- P1 설명 초안 사실 보존(unknownNumbers)·금지어, 1차 분석 실패 분기, 진열 중 수정 차단, 반려 → 재요청
- P1 필수 입력 차단, DB 제약(스키마 CHECK) 위반 거부
- P2 프롬프트 인젝션, 예산 상한, 화면 공통 상태(UI-001-017), 360px·키보드 접근성, 대시보드 3초

## 13. 미확정 사항 (QA가 추적할 리스크)
- 소표본 기준 30명, 운영자 승인 화면 범위, 이미지 형식·크기(S-17)
- 서비스 간 인증, AI 도구의 데이터 접근 방식, 네이버 API 호출 주체
- 금지어 목록 관리 위치·세부 규칙(S-10), 가격 통계 갱신 주기(S-09), 사업자번호 보관 방식(S-02)
- 모델·프롬프트 버전 관리, 작업 시간 상한, Redis 보관 기간, 월 예산
- LangSmith vs Langfuse(S-14)
- 아키텍처 문서는 PostgreSQL에 "AI 결과" 저장으로 적혀 있음 ↔ 스키마·API 명세는 미저장 → 문서 갱신 필요
