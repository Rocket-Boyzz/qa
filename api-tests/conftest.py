import psycopg
import pytest

from support import DB_CONNECT, signup_consumer

# backend 미구현 때문에 실패하는 것으로 확인된 시나리오(이름 → 이유). 실패를 xfail로 두어 CI는 통과시키되 보고서에 남긴다.
# strict라서 backend가 구현해 통과하면(XPASS) 실패로 알려 준다. 그때 이 목록에서 지운다.
KNOWN_BACKEND_GAPS = {
    "같은 Idempotency-Key로 주문을 다시 요청해도 가상 구매 이벤트는 다시 저장되지 않는다":
        "가상 주문이 Idempotency-Key를 아직 읽지 않는다(VirtualOrderController 주석, backend ROC-126)",
}


def pytest_bdd_apply_tag(tag, function):
    # 태그를 pytest 마커로 바꾸지 않는다. TC-EVT-001처럼 하이픈이 든 태그가 마커 경고를 내고, 계층 선택은 아래에서 한다.
    return True


def pytest_bdd_before_scenario(request, feature, scenario):
    """이 레포는 @API 시나리오만 실행한다(원본 .feature에는 @BE·@FE 시나리오도 섞일 수 있다)."""
    if "API" not in scenario.tags:
        pytest.skip("@API 태그가 없는 시나리오(다른 계층에서 실행)")
    reason = KNOWN_BACKEND_GAPS.get(scenario.name)
    if reason:
        request.node.add_marker(pytest.mark.xfail(reason=reason, strict=True))


@pytest.fixture
def consumer() -> dict:
    """20대 여성 소비자 한 명. 테스트마다 새로 가입시켜 이벤트가 섞이지 않는다."""
    return signup_consumer("20대", "여")


@pytest.fixture(scope="session")
def db():
    """이벤트·주문 저장 결과를 직접 조회하는 DB 연결(접속 정보는 support.DB_CONNECT). 읽기만 한다."""
    with psycopg.connect(**DB_CONNECT, autocommit=True) as connection:
        yield connection
