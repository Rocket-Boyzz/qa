Feature: 행동 이벤트 수집
  소비자의 상세 조회·장바구니 담기·가상 구매를 behaviorEvent에 추가만 한다.
  상세 조회·장바구니 담기는 브라우저가 이벤트 ID를 만들어 보내고, 같은 ID는 한 번만 저장한다.
  가상 구매 이벤트는 주문 API가 주문과 함께 기록하고, 브라우저가 보내면 거절한다. 소비자 속성은 서버가 프로필에서 채운다.
  근거: ADR-015, ADR-026, ADR-028(제안), 데이터 스키마 behaviorEvent, 백엔드 API 명세(POST /events)

  Background:
    Given 20대 여성 소비자 C1이 로그인해 있고
    And 진열 중인 상품 A의 제시 가격은 3,000원이다

  # 설계 기법: 동등 분할 (이벤트 종류별 대표 행동). 가상 구매는 주문 API가 기록하므로 아래 시나리오로 따로 확인한다
  @TC-EVT-001 @P0 @FR-025 @FR-027 @FR-029 @AC-08 @BE @API
  Scenario Outline: 소비자 행동 하나는 공통 속성과 함께 이벤트 1건으로 저장된다
    When C1이 상품 A에서 <행동> 이벤트를 보내면
    Then 저장된 <이벤트 종류> 이벤트는 1건이다
    And 저장된 이벤트에 이벤트 ID, 소비자 ID, 상품 ID, 제시 가격, 발생 시각, 수신 시각이 모두 있다
    And 저장된 이벤트의 연령대는 20대이고 성별은 여다

    Examples:
      | 행동        | 이벤트 종류  |
      | 상세 조회   | product_view |
      | 장바구니 담기 | cart_add   |

  # 메모: 가상 구매 이벤트 기록 주체는 ADR-028(제안). 수량이 2여도 주문 품목 하나당 이벤트는 1건이다
  @TC-EVT-001 @P0 @FR-026 @FR-029 @AC-08 @BE @API
  Scenario: 가상 주문을 완료하면 주문 품목마다 가상 구매 이벤트가 1건 저장된다
    When C1이 상품 A를 2개 바로 구매하면
    Then 저장된 virtual_purchase 이벤트는 1건이다
    And 그 이벤트의 상품 ID, 제시 가격, 수량은 주문 항목과 같다
    And 저장된 이벤트의 연령대는 20대이고 성별은 여다

  @TC-EVT-001 @P0 @FR-029 @AC-08 @BE @API
  Scenario: 브라우저가 가상 구매 이벤트를 직접 보내면 거절하고 저장하지 않는다
    When C1이 상품 A 가상 구매 이벤트를 이벤트 수집 API로 보내면
    Then 응답 상태 코드는 400이다
    And 오류 코드는 INVALID_EVENT다
    And 그 이벤트 ID로 저장된 이벤트는 0건이다

  # 메모: 연령대·성별·소비자 ID는 클라이언트 값을 믿지 않는다(ADR-015)
  @TC-EVT-001 @P0 @FR-029 @AC-08 @BE @API
  Scenario: 클라이언트가 보낸 연령대·성별은 무시하고 프로필 값을 저장한다
    When C1이 연령대를 40대, 성별을 남으로 적어 상품 A 상세 조회 이벤트를 보내면
    Then 저장된 이벤트의 연령대는 20대이고 성별은 여다

  # 설계 기법: 경계값 (전송 횟수 1, 2, 3)
  @TC-EVT-003 @P0 @FR-030 @AC-08 @BE @DB @API
  Scenario Outline: 같은 이벤트 ID를 여러 번 보내도 1건만 저장된다
    When C1이 이벤트 ID가 같은 상품 A 상세 조회 이벤트를 <전송 횟수>번 보내면
    Then 그 이벤트 ID로 저장된 이벤트는 1건이다
    And 응답의 중복 건수 합계는 <중복 건수>다

    Examples:
      | 전송 횟수 | 중복 건수 |
      | 1         | 0         |
      | 2         | 1         |
      | 3         | 2         |

  @TC-EVT-003 @P0 @FR-030 @AC-08 @BE @DB @API
  Scenario: 한 묶음 안에 같은 이벤트 ID가 두 번 있어도 1건만 저장된다
    When C1이 같은 이벤트 ID를 두 번 담은 이벤트 묶음을 한 번 보내면
    Then 그 이벤트 ID로 저장된 이벤트는 1건이다
    And 응답의 저장 건수는 1이고 중복 건수는 1이다

  @TC-EVT-003 @P0 @FR-030 @AC-08 @BE @DB @API
  Scenario: 중복으로 다시 보낸 이벤트는 처음 저장된 값을 바꾸지 않는다
    Given C1이 이벤트 ID E1로 상품 A 상세 조회 이벤트를 보냈고
    When C1이 이벤트 ID E1로 발생 시각만 다른 이벤트를 다시 보내면
    Then 이벤트 ID E1의 발생 시각은 처음 보낸 값이다

  # 메모: 가상 구매 이벤트의 중복 방지는 주문의 Idempotency-Key를 따른다(ADR-012, ADR-028 제안)
  @TC-EVT-003 @P0 @FR-030 @AC-08 @BE @API
  Scenario: 같은 Idempotency-Key로 주문을 다시 요청해도 가상 구매 이벤트는 다시 저장되지 않는다
    Given C1이 Idempotency-Key K1로 상품 A를 2개 바로 구매했고
    When C1이 같은 Idempotency-Key K1로 다시 구매를 요청하면
    Then C1의 가상 주문은 1건이다
    And 저장된 virtual_purchase 이벤트는 1건이다

  # 설계 기법: 동등 분할 (TC-EVT-001이 다루지 않은 목록 노출 이벤트)
  # 기준: 표준 이벤트는 impression·product_view·cart_add·virtual_purchase 4종(project-context 11-1)
  @TC-EVT-002 @P0 @FR-029 @BE @API
  Scenario: 목록 노출 이벤트도 공통 속성과 함께 1건 저장된다
    When C1이 상품 A에서 목록 노출 이벤트를 보내면
    Then 저장된 impression 이벤트는 1건이다
    And 저장된 이벤트에 이벤트 ID, 소비자 ID, 상품 ID, 제시 가격, 발생 시각, 수신 시각이 모두 있다
    And 저장된 이벤트의 연령대는 20대이고 성별은 여다

  # 메모: 가격 평가·월드컵 이벤트는 Should 구현 때 추가한다(project-context 11-1). 그 전까지 4종 밖의 종류는 거절한다
  @TC-EVT-002 @P1 @FR-029 @BE @API
  Scenario: 표준 4종이 아닌 이벤트 종류를 보내면 거절하고 저장하지 않는다
    When C1이 이벤트 종류를 "price_rating"으로 적어 상품 A 이벤트를 보내면
    Then 응답 상태 코드는 400이다
    And 오류 코드는 INVALID_EVENT다
    And 그 이벤트 ID로 저장된 이벤트는 0건이다

  # 설계 기법: 동등 분할 (브라우저가 보내야 하는 필드마다 하나씩 뺌)
  # 메모: 묶음에 틀린 이벤트가 하나라도 있으면 묶음 전체를 400 INVALID_EVENT로 거부한다(backend ReceivedEventParser)
  @TC-EVT-002 @P1 @FR-029 @BE @API
  Scenario Outline: 필수 필드가 빠진 이벤트는 거절하고 저장하지 않는다
    When C1이 <빠진 필드> 없이 상품 A 상세 조회 이벤트를 보내면
    Then 응답 상태 코드는 400이다
    And 오류 코드는 INVALID_EVENT다
    And C1의 저장된 이벤트는 0건이다

    Examples:
      | 빠진 필드 |
      | 이벤트 ID |
      | 상품 ID   |
      | 제시 가격 |
      | 발생 시각 |

  # 설계 기법: 동등 분할 (Background의 20대 여성과 다른 프로필)
  # 메모: TC-EVT-001 "클라이언트가 보낸 연령대·성별은 무시하고 프로필 값을 저장한다"가 같은 규칙을 FR-029로 확인한다
  @TC-EVT-004 @P0 @QA-03 @BE @API
  Scenario Outline: 이벤트의 연령대·성별은 보낸 소비자의 프로필 값으로 채운다
    Given <연령대> <성별> 소비자 C2가 로그인해 있고
    When C2가 상품 A에서 상세 조회 이벤트를 보내면
    Then C2의 이벤트에 저장된 연령대는 <연령대>이고 성별은 <저장 성별>이다

    Examples:
      | 연령대 | 성별 | 저장 성별 |
      | 30대   | 남성 | 남        |
      | 50대+  | 여성 | 여        |

  # 기준: consumerId는 토큰에서 채우고 클라이언트 값은 읽지 않는다(backend BehaviorEventService, ADR-015)
  @TC-EVT-004 @P0 @QA-03 @BE @API
  Scenario: 클라이언트가 보낸 소비자 ID는 무시하고 로그인한 소비자로 저장한다
    Given 30대 남성 소비자 C2가 로그인해 있고
    When C1이 소비자 ID를 C2로 적어 상품 A 상세 조회 이벤트를 보내면
    Then 그 이벤트의 소비자 ID는 C1이다
    And C2의 저장된 이벤트는 0건이다

  # 설계 기법: 동등 분할 (소비자가 아닌 역할)
  # 메모: 오류 코드 CONSUMER_ONLY는 backend 경로 규칙(/events/**) 구현값. frontend는 소비자 세션일 때만 이벤트를 만든다(frontend ADR 2026-10-30-behavior-event-delivery)
  # 메모: Background에 소비자 C1 로그인이 있지만, 이 시나리오의 요청은 <역할> 계정 토큰으로 보낸다
  @TC-EVT-005 @P0 @QA-03 @BE @API
  Scenario Outline: 기업·운영자 계정이 보낸 행동 이벤트는 거절하고 저장하지 않는다
    Given <역할> 계정으로 로그인해 있고
    When <역할> 계정이 상품 A 상세 조회 이벤트를 보내면
    Then 응답 상태 코드는 403이다
    And 오류 코드는 CONSUMER_ONLY다
    And 그 이벤트 ID로 저장된 이벤트는 0건이다

    Examples:
      | 역할   |
      | 기업   |
      | 운영자 |

  # 설계 기법: 경계값 (처음 1번 + 재시도 3번)
  # 기준: 연결 실패·시간 초과·5xx·429는 재시도 대상, 대기 1·2·4초(frontend ADR 2026-10-30-behavior-event-delivery)
  # 메모: 재시도 간격·대상 오류는 frontend 구현값. 서비스 플로우 4-4는 "최대 3회"만 정했다
  @TC-EVT-006 @P1 @QA-04 @FE
  Scenario Outline: 이벤트 전송이 실패하면 최대 3번 다시 보낸다
    Given 이벤트 수집 API가 <실패>로 계속 실패하고
    When C1이 상품 A 상세 화면을 보면
    Then 상세 조회 이벤트 전송은 처음 1번과 재시도 3번, 모두 4번 시도된다
    And 상품 A 상세 화면은 그대로 보인다

    Examples:
      | 실패      |
      | 연결 실패 |
      | 503 응답  |

  # 기준: 이벤트는 만들자마자 브라우저 임시 큐에 저장하고 서버가 받은 것만 지운다(frontend ADR 2026-10-30-behavior-event-delivery)
  @TC-EVT-006 @P1 @QA-04 @FE
  Scenario: 재시도까지 실패한 이벤트는 임시 큐에 남는다
    Given 이벤트 수집 API가 연결 실패로 계속 실패하고
    When C1이 상품 A 상세 화면을 보면
    Then 상세 조회 이벤트가 임시 큐에 남는다

  # 설계 기법: 동등 분할 (다시 보내는 계기)
  # 메모: 같은 이벤트 ID로 다시 보내야 서버가 중복을 거른다(TC-EVT-003)
  @TC-EVT-006 @P1 @QA-04 @FE
  Scenario Outline: 임시 큐에 남은 이벤트는 다시 보낼 수 있을 때 같은 이벤트 ID로 보낸다
    Given 상세 조회 이벤트 E1이 임시 큐에 남아 있고
    And 이벤트 수집 API가 다시 응답하고
    When <계기>
    Then 이벤트 E1을 같은 이벤트 ID로 다시 보낸다
    And 서버가 받은 뒤 임시 큐에서 E1이 지워진다

    Examples:
      | 계기                          |
      | 네트워크 연결이 돌아오면      |
      | C1이 서비스를 다시 열면       |

  # 설계 기법: 기대값 재계산 (보낸 고유 이벤트 100건 → 누락 0건·중복 0건. 100건 중 1건이 1%라 0건이어야 1% 미만)
  # 메모: 베타 기간 일일 누락·중복률 점검(RTM 메모)은 운영 측정이라 .feature로 쓰지 않았다. 측정 방법은 performance 문서에 둔다
  @TC-EVT-008 @P0 @NFR-002 @BE @DB @API
  Scenario: 같은 이벤트 묶음을 다시 보내도 저장 건수는 보낸 고유 이벤트 수와 같다
    When C1이 서로 다른 이벤트 ID 100건을 담은 상품 A 상세 조회 이벤트 묶음을 두 번 보내면
    Then 보낸 이벤트 ID 100개는 모두 1건씩 저장된다
    And C1의 저장된 이벤트는 100건이다

  # 기준: 거부한 묶음은 아무것도 저장하지 않고, 오류 details.eventIds에 틀린 이벤트 ID만 담는다(backend ReceivedEventParser)
  @TC-EVT-008 @P0 @NFR-002 @BE @API
  Scenario: 이벤트 묶음에 틀린 이벤트가 섞이면 틀린 이벤트 ID만 알려 준다
    When C1이 정상 상세 조회 이벤트 2건과 제시 가격이 0원인 이벤트 1건을 한 묶음으로 보내면
    Then 응답 상태 코드는 400이다
    And 오류 코드는 INVALID_EVENT다
    And 오류에 담긴 이벤트 ID는 제시 가격이 0원인 이벤트 1개뿐이다
    And C1의 저장된 이벤트는 0건이다

  # 기준: 400 INVALID_EVENT를 받으면 details.eventIds의 이벤트만 버리고 나머지는 바로 다시 보낸다(frontend ADR 2026-10-30-behavior-event-delivery)
  @TC-EVT-008 @P0 @NFR-002 @FE
  Scenario: 묶음 중 일부가 거부되면 거부된 이벤트만 버리고 나머지는 다시 보낸다
    Given 임시 큐에 상세 조회 이벤트 E1·E2·E3이 있고
    And 이벤트 수집 API가 E2만 틀렸다고 거부하고
    When 임시 큐의 이벤트를 보내면
    Then E1과 E3을 다시 보낸다
    And 임시 큐에서 E2가 지워진다
