"""레포별·연결점별 비기능 지표와 NFR 현황을 Markdown 표로 출력한다. Actions 실행 요약($GITHUB_STEP_SUMMARY)에 붙인다.

입력은 RESULTS_DIR(첫 인자)의 http.jsonl(api-tests/support.py), web.jsonl(e2e/fixtures.ts), api.json·e2e.json(results_summary.py와 같다)이다.
로컬(TEST_TARGET=local)이면 backend /actuator/prometheus, AI /metrics, 컨테이너 cgroup·이미지도 읽는다.
dev면 같은 지표를 dev backend 서버 안 Prometheus에서 AWS SSM으로 읽는다(METRICS_SINCE 이후 늘어난 값, 서버별 node_exporter). 이미지는 건너뛴다.
못 잰 줄은 "측정 못 함"으로 적고 계속한다. 보고만 하므로 종료 코드는 항상 0이다. 지표와 기준의 출처는 performance/README.md "레포별·연결점별 지표".
    python3 scripts/metrics_summary.py results >> "$GITHUB_STEP_SUMMARY"
"""
import csv
import functools
import json
import os
import re
import statistics
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

from results_summary import OTHER_LAYER, api_rows, e2e_rows

ROOT = Path(__file__).resolve().parent.parent
LOCAL = os.environ.get("TEST_TARGET", "local") != "dev"
BACKEND_URL = os.environ.get("BACKEND_URL", "http://localhost:8080")
AI_URL = os.environ.get("AI_URL", "http://localhost:8000")
FRONTEND_URL = os.environ.get("FRONTEND_URL", "http://localhost:3000")
AI_DIR = Path(os.environ.get("AI_DIR", ROOT.parent / "ai"))
COMPOSE = ["docker", "compose", "-f", str(ROOT / "docker-compose.test.yml")]
SERVICES = ("db", "backend", "ai", "frontend")
# backend SLO 버킷(backend application.properties)과 NFR-010이 쓰는 값
SLOW_MS = 3000
# infra dev 알림 규칙(deploy/dev/grafana/provisioning/alerting/rules.yaml)의 AI 작업 실패율
AI_JOB_FAIL_RATE = 0.2
# Test dev가 dev backend가 뜬 것을 확인한 시각(epoch 초). dev Prometheus 값은 이 시각 이후 늘어난 만큼만 센다. 없으면 최근 1시간.
SINCE = float(os.environ.get("METRICS_SINCE") or time.time() - 3600)
SPAN = "기동 이후" if LOCAL else f"실행 시간대 {(time.time() - SINCE) / 60:.0f}분, dev 전체"
DEV_SKIP = "건너뜀: dev에서는 읽지 않음"
NO_SSM = '건너뜀: BACKEND_INSTANCE_ID·AWS 키가 없어 dev Prometheus를 못 읽음(docs/test-env.md "dev 서버 대상")'
# dev Prometheus에서 읽는 카운터: (이름, 라벨 조건, 묶을 라벨). 로컬 엔드포인트에서 읽는 것과 같은 이름이다.
# SSM 출력 상한(24,000자) 때문에 서버에서 묶어 받는다. 라벨 조건은 로컬 코드가 거르는 것(/actuator, /metrics, /health)과 같다.
DEV_COUNTERS = [
    ("http_server_requests_seconds_count", 'job="backend",uri!~"/actuator.*"', "status"),
    ("http_server_requests_seconds_sum", 'job="backend",uri!~"/actuator.*"', ""),
    ("http_server_requests_seconds_bucket", 'job="backend",uri!~"/actuator.*",le="3.0"', "le"),
    ("hikaricp_connections_acquire_seconds_count", 'job="backend"', ""),
    ("hikaricp_connections_acquire_seconds_sum", 'job="backend"', ""),
    ("hikaricp_connections_timeout_total", 'job="backend"', ""),
    ("http_requests_total", 'job="ai",path!~"/metrics|/health"', "status"),
    ("http_request_duration_seconds_bucket", 'job="ai",path!~"/metrics|/health"', "le"),
    ("ai_jobs_total", 'job="ai"', "type,status"),
    ("ai_job_duration_seconds_bucket", 'job="ai"', "type,le"),
    ("ai_job_duration_seconds_sum", 'job="ai"', "type"),
]
# 경로의 UUID·정수 조각(API 공통 규칙: ID는 uuid, 카테고리만 정수)
ID = re.compile(r"/(?:\d+|[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})(?=/|$)")
SAMPLE = re.compile(r"^(\w+)(?:\{(.*)\})? (\S+)", re.M)
LABEL = re.compile(r'(\w+)="((?:[^"\\]|\\.)*)"')
LAYER_REPO = {"BE": "backend", "DB": "backend(DB)", "FE": "frontend", "AI": "ai", "API": "연결(API)", "E2E": "연결(E2E)", "PERF": "성능"}

ROWS: list[tuple] = []


def row(target: str, metric: str, value: str, limit: str = "미정", ok: bool | None = None, source: str = "") -> None:
    ROWS.append((target, metric, value, limit, "-" if ok is None else "통과" if ok else "**실패**", source))


def template(path: str) -> str:
    return ID.sub("/{id}", path.split("?")[0])


def p95(values: list[float]) -> float:
    """선형 보간(numpy 기본값과 같다). 손으로 다시 셀 때는 정렬한 값의 (n-1)×0.95번째 위치."""
    return values[0] if len(values) < 2 else statistics.quantiles(values, n=20, method="inclusive")[-1]


def ms(value: float) -> str:
    return f"{value:,.0f} ms"


def size(n: float) -> str:
    return f"{n / 1024 / 1024:,.1f} MiB" if n >= 1024 * 1024 else f"{n / 1024:,.1f} KiB"


def fetch(url: str) -> tuple[bytes, float]:
    start = time.perf_counter()
    with urllib.request.urlopen(url, timeout=10) as response:
        body = response.read()
    return body, (time.perf_counter() - start) * 1000


def prom(url: str) -> list[tuple[str, dict, float]]:
    """Prometheus 텍스트 형식을 (이름, 라벨, 값)으로 편다."""
    text = fetch(url)[0].decode()
    return [(name, dict(LABEL.findall(labels or "")), float(value)) for name, labels, value in SAMPLE.findall(text)]


def increase(name: str, match: str, by: str) -> str:
    """SINCE 이후 늘어난 값(지금 값 − SINCE 때 값). SINCE에 없던 시계열은 지금 값 전체를 쓴다(or 뒤).
    increase()를 쓰지 않는 이유: 실행 중 처음 생긴 시계열의 첫 값을 0이 아니라 시작점으로 보아 적게 센다."""
    agg = f"sum by ({by})" if by else "sum"
    now = f"{agg} ({name}{{{match}}})"
    return f"({now} - {agg} ({name}{{{match}}} @ {SINCE:.0f})) or {now}"


@functools.cache
def dev_prometheus() -> dict[str, list[dict]]:
    """dev backend 서버 안 Prometheus(127.0.0.1:9090)에 SSM(scripts/dev_ssm.sh)으로 PromQL을 보내 결과를 받는다."""
    window = f"{max(60, time.time() - SINCE):.0f}s"
    queries = {name: increase(name, match, by) for name, match, by in DEV_COUNTERS} | {
        "mem": f"max_over_time((node_memory_MemTotal_bytes - node_memory_MemAvailable_bytes)[{window}:15s])",
        "mem_total": "node_memory_MemTotal_bytes",
        "swap": f"max_over_time((node_memory_SwapTotal_bytes - node_memory_SwapFree_bytes)[{window}:15s])",
        "cpu": f'1 - avg by (instance) (rate(node_cpu_seconds_total{{mode="idle"}}[{window}]))',
        "cpu_max": f'max_over_time((1 - avg by (instance) (rate(node_cpu_seconds_total{{mode="idle"}}[1m])))[{window}:15s])',
    }
    remote = "set -e\n" + "".join(f"curl -sS 'http://127.0.0.1:9090/api/v1/query?{urllib.parse.urlencode({'query': q})}'; echo\n"
                                  for q in queries.values())
    out = subprocess.run([str(ROOT / "scripts" / "dev_ssm.sh"), "qa dev metrics"], input=remote, capture_output=True, text=True, timeout=400)
    if out.returncode:
        raise RuntimeError(" ".join(out.stderr.split())[-200:])
    lines = [line for line in out.stdout.splitlines() if line]
    if len(lines) != len(queries):
        raise RuntimeError(f"응답 {len(lines)}줄 · 질의 {len(queries)}개(SSM 출력 24,000자 상한을 넘었는지)")
    results = {}
    for key, line in zip(queries, lines):
        body = json.loads(line)
        if body["status"] != "success":
            raise RuntimeError(f"{key}: {body.get('error')}")
        results[key] = body["data"]["result"]
    return results


def metrics(job: str) -> list[tuple[str, dict, float]]:
    """로컬은 엔드포인트를 그대로(기동 이후 누적), dev는 Prometheus에서 SINCE 이후 늘어난 값을 같은 (이름, 라벨, 값) 모양으로 준다."""
    if LOCAL:
        return prom(f"{BACKEND_URL}/actuator/prometheus" if job == "backend" else f"{AI_URL}/metrics")
    return [(name, r["metric"], float(r["value"][1]))
            for name, match, _ in DEV_COUNTERS if f'job="{job}"' in match for r in dev_prometheus()[name]]


def bucket_p95(buckets: dict[float, float]) -> str:
    """히스토그램 누적 버킷에서 95%를 넘는 첫 버킷 상한."""
    total = buckets.get(float("inf"), 0)
    if not total:
        return "-"
    le = next(le for le, count in sorted(buckets.items()) if count >= 0.95 * total)
    return "> 마지막 버킷" if le == float("inf") else f"≤ {le:g} s"


def jsonl(results: Path, name: str) -> list[dict]:
    path = results / name
    if not path.exists():
        raise FileNotFoundError(f"{name} 없음(RESULTS_DIR를 주고 테스트를 실행했는지)")
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def api_calls(target: str, label: str, calls: list[dict], source: str) -> None:
    """API 호출 기록을 전체 p95·느린 API 5개·4xx·5xx 줄로 남긴다."""
    if not calls:
        row(target, label, "기록 없음", source=source)
        return
    times = [c["ms"] for c in calls]
    row(target, f"{label} 응답 p95 ({len(calls):,}건)", f"{ms(p95(times))} · 평균 {ms(statistics.mean(times))} · 최대 {ms(max(times))}",
        "3초", p95(times) <= SLOW_MS, source)
    by_api: dict[str, list[float]] = defaultdict(list)
    for c in calls:
        by_api[f"{c['method']} {template(c['path'])}"].append(c["ms"])
    slowest = sorted(by_api.items(), key=lambda item: p95(item[1]), reverse=True)[:5]
    row(target, f"{label} p95 느린 API 5개", "<br>".join(f"`{api}` {ms(p95(t))} ({len(t)}건)" for api, t in slowest),
        "3초", all(p95(t) <= SLOW_MS for _, t in slowest), source)
    for kind in ("4", "5"):
        hit = Counter(f"`{c['method']} {template(c['path'])}` {c['status']}" for c in calls if str(c["status"]).startswith(kind))
        row(target, f"{label} {kind}xx 응답", f"{sum(hit.values())}건" + "".join(f"<br>{k} ×{n}" for k, n in hit.most_common(5)),
            source=source)


def infra_containers(_: Path) -> None:
    lines = []
    for service in SERVICES:
        out = subprocess.run([*COMPOSE, "exec", "-T", service, "cat", "/sys/fs/cgroup/memory.peak", "/sys/fs/cgroup/cpu.stat"],
                             capture_output=True, text=True, timeout=30)
        if out.returncode:
            lines.append(f"{service}: 측정 못 함({out.stderr.strip()[:60]})")
            continue
        peak, *stat = out.stdout.split("\n")
        cpu = dict(line.split() for line in stat if line)
        lines.append(f"{service}: {size(int(peak))} · CPU {int(cpu['usage_usec']) / 1e6:,.1f} s")
    row("infra", "컨테이너 최대 메모리 · CPU 사용 시간(기동 이후)", "<br>".join(lines), source="cgroup")


def infra_servers(_: Path) -> None:
    """dev 서버 두 대(backend·ai)의 node_exporter. 컨테이너별 값은 Prometheus에 없다(cAdvisor 없음)."""
    by: dict[str, dict] = defaultdict(dict)
    for key in ("mem", "mem_total", "swap", "cpu", "cpu_max"):
        for r in dev_prometheus()[key]:
            by[r["metric"]["instance"]][key] = float(r["value"][1])
    row("infra", f"서버 최대 메모리 · CPU ({SPAN})",
        "<br>".join(f"{name}: 메모리 {size(v['mem'])} / {size(v['mem_total'])} · 스왑 {size(v['swap'])} · "
                    f"CPU 평균 {v['cpu']:.0%} · 최대 {v['cpu_max']:.0%}(1분 평균)" for name, v in sorted(by.items())) or "값 없음",
        source="node_exporter")


def infra_images(_: Path) -> None:
    out = subprocess.run([*COMPOSE, "images", "--format", "json"], capture_output=True, text=True, timeout=30, check=True)
    images = json.loads(out.stdout or "null") or []  # 컨테이너가 없으면 null을 낸다
    row("infra", "이미지 크기", "<br>".join(f"{i['ContainerName']}: {size(i['Size'])}" for i in images) or "컨테이너 없음",
        source="docker compose images")


def infra_health(_: Path) -> None:
    targets = [("backend", f"{BACKEND_URL}/actuator/health")] + ([("ai", f"{AI_URL}/health")] if LOCAL else [])
    for name, url in targets:
        times, ok = [], 0
        for _ in range(10):
            try:
                times.append(fetch(url)[1])
                ok += 1
            except OSError:
                pass
        value = f"평균 {ms(statistics.mean(times))} · 최대 {ms(max(times))} · " if times else ""
        row("infra", f"헬스체크 10회 ({name})", f"{value}성공 {ok}/10", source=url.split("//")[1].split("/", 1)[1])


def backend_client(results: Path) -> None:
    api_calls("backend", "API", jsonl(results, "http.jsonl"), "api-tests")


def backend_server(_: Path) -> None:
    count = total = fast = errors = 0.0
    for name, labels, value in metrics("backend"):
        if labels.get("uri", "").startswith("/actuator"):
            continue
        if name == "http_server_requests_seconds_count":
            count += value
            errors += value if labels.get("status", "").startswith("5") else 0
        elif name == "http_server_requests_seconds_sum":
            total += value
        elif name == "http_server_requests_seconds_bucket" and labels.get("le") == "3.0":
            fast += value
    if not count:
        row("backend", "서버 측 요청", "요청 없음", source="/actuator/prometheus")
        return
    row("backend", f"서버 측 평균 응답 ({count:,.0f}건, {SPAN})", ms(total / count * 1000), source="/actuator/prometheus")
    row("backend", "서버 측 3초 이내 비율", f"{fast / count:.2%}", "100%", fast == count, "/actuator/prometheus")
    row("backend", "서버 측 5xx", f"{errors:,.0f}건", source="/actuator/prometheus")


def backend_db(_: Path) -> None:
    hikari = {name: value for name, _, value in metrics("backend") if name.startswith("hikaricp_connections_")}
    acquired = hikari.get("hikaricp_connections_acquire_seconds_count", 0)
    average = hikari.get("hikaricp_connections_acquire_seconds_sum", 0) / acquired * 1000 if acquired else 0
    row("backend→DB", f"커넥션 획득 평균 ({acquired:,.0f}회)", f"{average:.2f} ms", source="Hikari")
    timeouts = hikari.get("hikaricp_connections_timeout_total", 0)
    row("backend→DB", "커넥션 획득 타임아웃", f"{timeouts:,.0f}건", "0건", timeouts == 0, "Hikari")


def frontend_pages(results: Path) -> None:
    pages = [r for r in jsonl(results, "web.jsonl") if r["kind"] == "page"]
    if not pages:
        row("frontend", "화면 표시", "기록 없음", source="E2E")
        return
    for key, label in (("ttfb", "TTFB"), ("dcl", "DOMContentLoaded"), ("load", "load"), ("lcp", "LCP")):
        values = [p[key] for p in pages if p.get(key) is not None]
        if values:
            row("frontend", f"{label} 중앙값 · 최대 ({len(values)}회)", f"{ms(statistics.median(values))} · {ms(max(values))}", source="E2E")
    by_page: dict[str, list[float]] = defaultdict(list)
    for p in pages:
        if p.get("lcp") is not None:
            by_page[template(p["path"])].append(p["lcp"])
    slowest = sorted(by_page.items(), key=lambda item: max(item[1]), reverse=True)[:5]
    row("frontend", "LCP 느린 화면 5개(최대)", "<br>".join(f"`{page}` {ms(max(t))} ({len(t)}회)" for page, t in slowest),
        "미정(대시보드는 3초, NFR-010)", source="E2E")


def frontend_bundle(_: Path) -> None:
    html = fetch(f"{FRONTEND_URL}/")[0].decode()
    sums: dict[str, list[int]] = defaultdict(list)
    for asset in sorted(set(re.findall(r'(?:src|href)="(/assets/[^"]+\.(js|css))"', html))):
        sums[asset[1]].append(len(fetch(f"{FRONTEND_URL}{asset[0]}")[0]))
    row("frontend", "첫 화면 JS · CSS 크기(압축 전)",
        " · ".join(f"{kind.upper()} {size(sum(s))}({len(s)}개)" for kind, s in sorted(sums.items(), reverse=True)) or "assets 없음",
        source="index.html")


def frontend_backend(results: Path) -> None:
    api_calls("frontend→backend", "브라우저 API", [r for r in jsonl(results, "web.jsonl") if r["kind"] == "api"], "E2E")


def backend_ai(_: Path) -> None:
    requests_, errors = 0.0, 0.0
    http_buckets: dict[float, float] = defaultdict(float)
    jobs: dict[str, Counter] = defaultdict(Counter)
    job_buckets: dict[str, dict[float, float]] = defaultdict(lambda: defaultdict(float))
    job_sum: dict[str, float] = defaultdict(float)
    for name, labels, value in metrics("ai"):
        if labels.get("path") in ("/metrics", "/health"):
            continue
        if name == "http_requests_total":
            requests_ += value
            errors += value if labels.get("status", "").startswith("5") else 0
        elif name == "http_request_duration_seconds_bucket":
            http_buckets[float(labels["le"])] += value
        elif name == "ai_jobs_total":
            jobs[labels["type"]][labels["status"]] += value
        elif name == "ai_job_duration_seconds_bucket":
            job_buckets[labels["type"]][float(labels["le"])] += value
        elif name == "ai_job_duration_seconds_sum":
            job_sum[labels["type"]] += value
    row("backend→AI", "AI가 받은 요청 · 5xx", f"{requests_:,.0f}건 · 5xx {errors:,.0f}건", source="AI /metrics")
    row("ai", "AI 응답 p95(작업 실행 시간 제외)", bucket_p95(http_buckets), source="AI /metrics")
    for job_type, counts in sorted(jobs.items()):
        done = sum(counts.values())
        if not done:  # dev: 이 실행 시간대에 없던 종류
            continue
        failed = counts.get("FAILED", 0)
        row("backend→AI", f"작업 {job_type} (LLM mock)" if LOCAL else f"작업 {job_type}",
            f"{done:,.0f}건 · 실패 {failed:,.0f} · 평균 {job_sum[job_type] / done:.2f} s · p95 {bucket_p95(job_buckets[job_type])}",
            "실패율 20% 미만", failed / done < AI_JOB_FAIL_RATE, "AI /metrics")


def ai_llm(_: Path) -> None:
    folder = AI_DIR / "docs" / "eval"
    if not folder.exists():
        row("AI→LLM", "평가 보고서", f"건너뜀: {folder} 없음(ai 체크아웃 필요)", source="ai docs/eval")
        return
    for kind, label in (("insight", "인사이트 평가"), ("register", "상품 등록 평가")):
        reports = sorted(folder.glob(f"{kind}-[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9].json"))
        if not reports:
            row("AI→LLM", label, "보고서 없음", source="ai docs/eval")
            continue
        report = json.loads(reports[-1].read_text(encoding="utf-8"))
        meta, s = report["meta"], report["summary"]
        run = f"{meta['date']} · {meta['model']} · `{str(meta.get('commit', ''))[:7]}`"
        if kind == "insight":
            found = len(s["identifiedCases"])
            row("AI→LLM", f"{label} ({run})", f"패턴 식별 {found}/{s['cases']} · 수치 일치 {s['numbersRate']:.0%}",
                "9/10 이상 · 100%(NFR-004)", found >= 0.9 * s["cases"] and s["numbersRate"] == 1, reports[-1].name)
        else:
            row("AI→LLM", f"{label} ({run})", f"필수 항목 충족 {s['met']}/{s['total']} ({s['rate']:.0%})",
                "90% 이상(NFR-005)", s["rate"] >= 0.9, reports[-1].name)
        took = f" · {s['seconds']:,.0f} s" if "seconds" in s else ""
        row("AI→LLM", f"{label} LLM 사용",
            f"호출 {s['llmCalls']}회 · 토큰 입력 {s['inputTokens']:,} · 출력 {s['outputTokens']:,} · ${s['costUsd']:.4f}{took}",
            source=reports[-1].name)


# (대상, 지표, dev에서, 함수). dev에서: same=같은 방법, ssm=dev Prometheus(SSM), skip=건너뜀.
COLLECTORS = [
    ("infra", "메모리 · CPU", "ssm", infra_containers if LOCAL else infra_servers),
    ("infra", "이미지 크기", "skip", infra_images),
    ("infra", "헬스체크", "same", infra_health),
    ("backend", "API 응답(클라이언트 측)", "same", backend_client),
    ("backend", "서버 측 응답", "ssm", backend_server),
    ("backend→DB", "커넥션 풀", "ssm", backend_db),
    ("frontend", "화면 표시 시간", "same", frontend_pages),
    ("frontend", "번들 크기", "same", frontend_bundle),
    ("frontend→backend", "브라우저 API", "same", frontend_backend),
    ("backend→AI", "AI 요청 · 작업", "ssm", backend_ai),
    ("AI→LLM", "평가 보고서", "same", ai_llm),
]


def nfr_section(results: Path) -> list[str]:
    outcomes: dict[str, Counter] = defaultdict(Counter)
    for name, read in (("api.json", api_rows), ("e2e.json", e2e_rows)):
        if (results / name).exists():
            for r in read(results / name):
                if not r["reason"].startswith(OTHER_LAYER):
                    for tc in r["tc"]:
                        outcomes[tc][r["outcome"]] += 1
    lines = ["### 비기능 요구사항(NFR)", "", "| NFR | 요구사항 | 계층(레포) | 이번 실행 TC | RTM |", "|---|---|---|---|---|"]
    with open(ROOT / "docs" / "rtm.csv", encoding="utf-8") as f:
        for req in csv.DictReader(f):
            if req["category"] != "비기능":
                continue
            tcs = [tc for tc in req["tc_ids"].split(";") if tc]
            seen = Counter()
            for tc in tcs:
                seen.update(outcomes[tc])
            failed = [tc for tc in tcs if outcomes[tc]["failed"]]
            ran = f"통과 {seen['passed']} · 실패 {seen['failed']} · 건너뜀 {seen['skipped']}" if seen else "이번 실행에 없음"
            if failed:
                ran += f"<br>**실패**: {', '.join(failed)}"
            layers = " · ".join(dict.fromkeys(LAYER_REPO.get(layer, layer) for layer in req["test_layer"].split(";") if layer))
            lines.append(f"| {req['req_id']} | {req['title']} | {layers} | {ran} | {req['status']}({req['automation']}) |")
    return lines + [""]


def main() -> None:
    results = Path(sys.argv[1] if len(sys.argv) > 1 else "results")
    ssm = None  # dev에서 SSM 줄을 못 읽는 이유. SSM은 한 번만 시도한다(실패하면 줄마다 다시 기다리지 않게).
    if not LOCAL and not os.environ.get("BACKEND_INSTANCE_ID"):
        ssm = NO_SSM
    elif not LOCAL:
        try:
            dev_prometheus()
        except Exception as error:
            ssm = f"측정 못 함(dev Prometheus): {type(error).__name__} {' '.join(str(error).split())[-160:]}"
    for target, metric, dev, collect in COLLECTORS:
        if not LOCAL and (dev == "skip" or dev == "ssm" and ssm):
            row(target, metric, DEV_SKIP if dev == "skip" else ssm)
            continue
        try:
            collect(results)
        except Exception as error:  # 한 지표가 실패해도 나머지는 남긴다
            row(target, metric, f"측정 못 함: {type(error).__name__} {' '.join(str(error).split())[:100]}")  # 줄바꿈은 표를 깬다
    lines = [f"## 레포별·연결점별 지표 ({'local' if LOCAL else 'dev'})", "",
             "기준이 '미정'인 지표는 값만 남긴다(docs/project-context.md 13장). 출처·계산법: performance/README.md \"레포별·연결점별 지표\"."
             + ("" if LOCAL else f" 출처가 /actuator/prometheus·Hikari·AI /metrics·node_exporter인 줄은 dev Prometheus에서 읽은 {SPAN} 값이다(다른 사람 요청 포함)."), "",
             "| 대상 | 지표 | 값 | 기준 | 판정 | 출처 |", "|---|---|---|---|---|---|"]
    lines += ["| " + " | ".join(r) + " |" for r in ROWS]
    print("\n".join(lines + [""] + nfr_section(results)))


if __name__ == "__main__":
    main()
