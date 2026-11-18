import json
import os
import warnings
from pathlib import Path

import psycopg
import pytest

from support import DB_CONNECT, ON_DEV, hide_listed_products, signup_consumer, skip_on_dev

# backend 미구현 때문에 실패하는 것으로 확인된 시나리오(이름 → 이유). 실패를 xfail로 두어 CI는 통과시키되 보고서에 남긴다.
# strict라서 backend가 구현해 통과하면(XPASS) 실패로 알려 준다. 그때 이 목록에서 지운다. 지금은 없다(Idempotency-Key는 backend ROC-126 구현으로 통과).
KNOWN_BACKEND_GAPS: dict[str, str] = {}

# backend 레포의 .feature 복사본 폴더. 거기서 @todo가 붙었거나 복사본에 아직 없는 시나리오는 backend가 구현하지 않은 것이라 건너뛴다.
# 폴더가 없으면(backend를 옆에 두지 않은 경우) 이 판단 없이 모두 실행한다. CI는 워크플로가 BACKEND_FEATURES_DIR을 지정한다.
BACKEND_FEATURES_DIR = Path(
    os.environ.get("BACKEND_FEATURES_DIR") or Path(__file__).resolve().parents[2] / "backend/src/test/resources/features"
)

# qa Test env에서 실행할 수 없는 @API 시나리오(이름 → 이유). 건너뛴다. 실행할 수 있게 되면 step을 연결하고 여기서 지운다.
_MOCK_ALWAYS_VALID = "LLM_MODE=mock은 늘 검증을 통과하는 응답만 줘서 qa에서 재현할 수 없음(ai 레포 tests가 확인)"
QA_PENDING = {
    "8개 항목 중 하나라도 비어 있으면 스키마 검사에 실패한다": _MOCK_ALWAYS_VALID,
    "8개 항목과 charts가 모두 채워지고 근거 지표가 있으면 스키마 검사를 통과한다": "검사기에 넣을 인사이트를 qa가 정할 수 없음(ai 레포 tests가 확인)",
    "3번 모두 검증에 실패하면 인사이트를 보여주지 않고 작업을 실패로 끝낸다": _MOCK_ALWAYS_VALID,
    "AI 인사이트 작업이 실패해도 대시보드 지표는 그대로 조회된다": "LLM mock으로 작업이 늘 COMPLETED라 FAILED 작업을 만들 수 없음(ai를 멈추지 않는 실패 스위치가 필요)",
}

# dev 서버에서만 실행할 수 없는 시나리오(이름 → 이유). DB 직접 조회·ai 로그처럼 단계 단위로 막히는 것은 support.skip_on_dev가 맡는다.
DEV_UNSUPPORTED = {
    "네이버 조회가 모두 실패한 1차 분석 결과의 트렌드 카드에는 수치가 없다": "dev backend에는 네이버 키가 있어 조회가 모두 실패하는 상황을 만들 수 없음",
}


def _backend_scenarios() -> tuple[set[str], set[str]]:
    """backend 복사본의 (전체 시나리오 이름, @todo가 붙은 시나리오 이름). 태그 줄은 바로 아래 Scenario(Outline) 줄에 붙는다."""
    names: set[str] = set()
    todo: set[str] = set()
    for feature in BACKEND_FEATURES_DIR.glob("*.feature"):
        tags: list[str] = []
        for line in feature.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("@"):
                tags += line.split()
            elif line.startswith(("Scenario:", "Scenario Outline:")):
                name = line.split(":", 1)[1].strip()
                names.add(name)
                if "@todo" in tags:
                    todo.add(name)
                tags = []
            elif line and not line.startswith("#"):
                tags = []
    return names, todo


BACKEND_SCENARIOS, BACKEND_TODO_SCENARIOS = _backend_scenarios()


def pytest_bdd_apply_tag(tag, function):
    # 태그를 pytest 마커로 바꾸지 않는다. TC-EVT-001처럼 하이픈이 든 태그가 마커 경고를 내고, 계층 선택은 아래에서 한다.
    return True


def pytest_bdd_before_scenario(request, feature, scenario):
    """이 레포는 @API 시나리오만 실행한다(원본 .feature에는 @BE·@FE 시나리오도 섞일 수 있다)."""
    if "API" not in scenario.tags:
        pytest.skip("@API 태그가 없는 시나리오(다른 계층에서 실행)")
    # 실행 요약(RESULTS_DIR)에 TC별로 묶어 보이게 TC ID를 남긴다.
    request.node.user_properties += [("tc", [tag for tag in scenario.tags if tag.startswith("TC-")]), ("scenario", scenario.name)]
    pending = QA_PENDING.get(scenario.name)
    if pending:
        pytest.skip(f"qa Test env에서 실행 불가: {pending}")
    if ON_DEV and scenario.name in DEV_UNSUPPORTED:
        pytest.skip(f"dev에서 확인할 수 없음: {DEV_UNSUPPORTED[scenario.name]}")
    # backend 복사본 기준 판단은 @BE 시나리오에만 한다. @BE 없는 @API 시나리오(예: flow.feature)는 backend로 복사되지 않는다.
    if "BE" in scenario.tags:
        if scenario.name in BACKEND_TODO_SCENARIOS:
            pytest.skip("backend 미구현(@todo)")
        if BACKEND_SCENARIOS and scenario.name not in BACKEND_SCENARIOS:
            pytest.skip("backend 미구현(backend 복사본에 아직 없음)")
    reason = KNOWN_BACKEND_GAPS.get(scenario.name)
    if reason:
        request.node.add_marker(pytest.mark.xfail(reason=reason, strict=True))


@pytest.fixture
def consumer() -> dict:
    """20대 여성 소비자 한 명. 테스트마다 새로 가입시켜 이벤트가 섞이지 않는다."""
    return signup_consumer("20대", "여")


@pytest.fixture(scope="session")
def db():
    """이벤트·주문 저장 결과를 직접 조회하는 DB 연결(접속 정보는 support.DB_CONNECT). 검증은 읽기만 하고, 쓰기는 API로 못 하는 데이터 준비(상품 진열일)에만 쓴다."""
    skip_on_dev("DB 직접 조회(dev RDS는 외부에 열려 있지 않음)")
    with psycopg.connect(**DB_CONNECT, autocommit=True) as connection:
        yield connection


@pytest.fixture(scope="session", autouse=True)
def hide_listed():
    """세션이 끝나면 테스트가 진열한 상품을 내린다(support.hide_listed_products). 내리지 못한 상품은 경고로 남긴다."""
    yield
    failed = hide_listed_products()
    if failed:
        warnings.warn(f"테스트 상품을 내리지 못함: {', '.join(failed)}")


# ---- 실행 요약 ----
# RESULTS_DIR가 있으면 시나리오별 결과를 api.json으로 남긴다. scripts/results_summary.py가 TC별 표로 바꿔 Actions 실행 요약에 붙인다.
_RESULTS: dict[str, dict] = {}


def pytest_sessionstart(session):
    # support.api()가 응답 시간을 덧붙이는 http.jsonl을 실행마다 새로 쓴다(scripts/metrics_summary.py).
    if results_dir := os.environ.get("RESULTS_DIR"):
        Path(results_dir).mkdir(parents=True, exist_ok=True)
        Path(results_dir, "http.jsonl").unlink(missing_ok=True)


def pytest_runtest_logreport(report):
    row = _RESULTS.setdefault(report.nodeid, {"name": report.nodeid.split("::")[-1], "tc": [], "outcome": "passed", "reason": ""})
    props = dict(report.user_properties)
    row["tc"] = props.get("tc", row["tc"])
    row["name"] = props.get("scenario", row["name"])
    if report.failed:
        row["outcome"] = "failed"
    elif report.skipped and row["outcome"] != "failed":
        row["outcome"] = "skipped"
        row["reason"] = report.longrepr[2].removeprefix("Skipped: ") if isinstance(report.longrepr, tuple) else str(report.longrepr)


def pytest_sessionfinish(session):
    results_dir = os.environ.get("RESULTS_DIR")
    if results_dir:
        Path(results_dir).mkdir(parents=True, exist_ok=True)
        Path(results_dir, "api.json").write_text(json.dumps(list(_RESULTS.values()), ensure_ascii=False), encoding="utf-8")
