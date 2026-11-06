Feature: 권한 분리
  사용자 식별은 JWT 토큰의 계정 ID와 역할로 한다. URL의 ID는 믿지 않는다.
  기업은 자사 상품과 그 집계 지표·AI 인사이트만 조회한다.
  근거: ADR-008, ADR-009, ADR-011, 화면 흐름도 SCR-034

  # 설계 기법: 결정 테이블 (역할 × 화면)
  # 메모: 화면 경로 이름은 화면 흐름도 기준. 실제 라우트가 정해지면 연결 코드에서 맞춘다
  @TC-AUTH-006 @P0 @FR-003 @FE @E2E
  Scenario Outline: 계정 유형에 맞지 않는 화면에 들어가면 접근 권한 없음 화면을 보여준다
    Given <역할> 계정으로 로그인해 있고
    When <화면>에 들어가면
    Then 접근 권한 없음 화면이 보인다

    Examples:
      | 역할   | 화면                 |
      | 소비자 | 기업 대시보드        |
      | 소비자 | 운영자 요청 목록     |
      | 기업   | 운영자 요청 목록     |
      | 운영자 | 기업 대시보드        |

  @TC-AUTH-006 @P0 @FR-003 @FE @E2E
  Scenario Outline: 계정 유형에 맞는 화면에는 들어갈 수 있다
    Given <역할> 계정으로 로그인해 있고
    When <화면>에 들어가면
    Then <화면>이 보인다

    Examples:
      | 역할   | 화면             |
      | 소비자 | 장보기           |
      | 기업   | 기업 대시보드    |
      | 운영자 | 운영자 요청 목록 |

  # 서버 확인용으로 나눈 시나리오. 접근 권한 없음 화면은 위 시나리오(@FE @E2E)가 확인한다
  # 메모: API 경로는 API 명세 기준. 기업 대시보드는 그 기업의 상품으로 요청한다
  @TC-AUTH-006 @P0 @FR-003 @BE
  Scenario Outline: 계정 유형에 맞지 않는 API를 요청하면 거부한다
    Given <역할> 계정으로 로그인해 있고
    When <기능> API를 요청하면
    Then 응답 상태 코드는 403이다

    Examples:
      | 역할   | 기능                  |
      | 소비자 | 기업 대시보드 조회    |
      | 소비자 | 운영자 요청 목록 조회 |
      | 기업   | 운영자 요청 목록 조회 |
      | 운영자 | 기업 대시보드 조회    |

  @TC-AUTH-006 @P0 @FR-003 @BE
  Scenario Outline: 계정 유형에 맞는 API는 요청할 수 있다
    Given <역할> 계정으로 로그인해 있고
    When <기능> API를 요청하면
    Then 응답 상태 코드는 200이다

    Examples:
      | 역할   | 기능                  |
      | 기업   | 기업 대시보드 조회    |
      | 운영자 | 운영자 요청 목록 조회 |

  # 메모: 오류 코드 이름 FORBIDDEN_COMPANY는 제안 단계(ADR-011). 확정되면 고친다
  @TC-AUTH-007 @P0 @FR-003 @BR-006 @AC-10 @NFR-006 @BE @API
  Scenario: 기업 A가 기업 B 상품의 대시보드를 요청하면 거부하고 데이터를 주지 않는다
    Given 기업 A와 기업 B가 있고 상품 B1은 기업 B의 상품이다
    And 기업 A 계정으로 로그인해 있고
    When 상품 B1의 대시보드를 요청하면
    Then 응답 상태 코드는 403이다
    And 오류 코드는 FORBIDDEN_COMPANY다
    And 응답에 상품 B1의 지표가 없다

  @TC-AUTH-007 @P0 @BR-006 @AC-10 @NFR-006 @BE @API
  Scenario: 기업은 자사 상품의 대시보드를 조회할 수 있다
    Given 기업 A와 기업 B가 있고 상품 A1은 기업 A의 상품이다
    And 기업 A 계정으로 로그인해 있고
    When 상품 A1의 대시보드를 요청하면
    Then 응답 상태 코드는 200이다

  @TC-AUTH-009 @P0 @BR-006 @AC-10 @NFR-006 @BE @API
  Scenario: 기업 A가 기업 B 상품의 AI 인사이트를 요청하면 거부하고 AI 서버를 부르지 않는다
    Given 기업 A와 기업 B가 있고 상품 B1은 기업 B의 상품이다
    And 기업 A 계정으로 로그인해 있고
    When 상품 B1의 AI 인사이트를 요청하면
    Then 응답 상태 코드는 403이다
    And 오류 코드는 FORBIDDEN_COMPANY다
    And AI 서버에 인사이트 요청이 가지 않는다

  @TC-AUTH-009 @P0 @BR-006 @AC-10 @NFR-006 @BE @API
  Scenario: 기업 A가 기업 B의 AI 작업 ID로 결과를 조회하면 거부한다
    Given 기업 B가 상품 B1의 AI 인사이트를 요청해 작업 J1이 만들어졌고
    And 기업 A 계정으로 로그인해 있고
    When 작업 J1의 상태를 조회하면
    Then 응답 상태 코드는 403이다
    And 응답에 작업 J1의 결과가 없다

  # ── 자사 상품 목록 GET /company/products (backend ROC-194) ──
  # 기준: 기업은 토큰의 계정 ID로만 정하고 경로·쿼리에 기업 ID를 받지 않는다. 다른 기업 상품, 기업과 연결되지 않은 기존 상품, 승인 전 등록 건은 나오지 않는다
  #   (ADR-009, backend ADR 2026-11-04-company-product-list). 순서(listedAt 내림차순)와 커서 페이지는 여기서 보지 않는다
  # 설계 기법: 동등 분할 (자사 상품 / 다른 기업 상품)
  @TC-AUTH-010 @P0 @BR-006 @NFR-006 @BE @API
  Scenario: 자사 상품 목록에는 다른 기업의 상품이 나오지 않는다
    Given 기업 A와 기업 B가 있고 상품 B1은 기업 B의 상품이다
    And 기업 A의 진열 중인 상품 A1이 있고
    And 기업 A 계정으로 로그인해 있고
    When 자사 상품 목록 조회 API를 요청하면
    Then 응답 상태 코드는 200이다
    And 목록에는 다음 상품만 있다
      | 상품 | 상태   | 내린 시각 |
      | A1   | listed | null      |

  # 설계 기법: 동등 분할 (진열 중 / 내림). 내린 상품도 데이터를 지우지 않고(FR-048) 상태 hidden과 내린 시각으로 목록에 나온다
  @TC-AUTH-010 @P1 @FR-048 @BE @API
  Scenario: 자사 상품 목록에는 진열 중인 상품과 내린 상품이 함께 나온다
    Given 기업 A의 진열 중인 상품 A1이 있고
    And 기업 A가 상품 A2를 진열했다가 내렸고
    And 기업 A 계정으로 로그인해 있고
    When 자사 상품 목록 조회 API를 요청하면
    Then 응답 상태 코드는 200이다
    And 목록에는 다음 상품만 있다
      | 상품 | 상태   | 내린 시각 |
      | A1   | listed | null      |
      | A2   | hidden | 있음      |

  # 설계 기법: 동등 분할 (기업이 아닌 계정 유형). 문장은 TC-AUTH-006과 같다
  # TC-AUTH-006 Examples에 행을 더하지 않고 나눴다. backend에서 구현된 시나리오라 행을 더하면 복사본이 연결 코드 없이 바로 실패한다
  @TC-AUTH-010 @P0 @FR-003 @BE @API
  Scenario Outline: 기업이 아닌 계정이 자사 상품 목록을 요청하면 거부한다
    Given <역할> 계정으로 로그인해 있고
    When 자사 상품 목록 조회 API를 요청하면
    Then 응답 상태 코드는 403이다

    Examples:
      | 역할   |
      | 소비자 |
      | 운영자 |
