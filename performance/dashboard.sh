#!/usr/bin/env bash
# TC-DASH-015 대시보드 표시 시간 측정(NFR-010). 테스트 환경이 떠 있어야 한다(docs/test-env.md). 자세한 내용은 performance/README.md.
#   performance/dashboard.sh prepare   기준 데이터 만들기 + results/dashboard.properties
#   performance/dashboard.sh api       토큰 새로 받기 → JMeter(워밍업 → 측정) → HTML 리포트·요약
#   performance/dashboard.sh render    Playwright로 화면 표시 시간
#   performance/dashboard.sh all       위 셋을 차례로
set -euo pipefail
cd "$(dirname "$0")/.."

PY=${PYTHON:-.venv/bin/python}
OUT=performance/results

prepare() { "$PY" performance/dashboard_prepare.py; }

api() {
  "$PY" performance/dashboard_prepare.py --login
  rm -rf "$OUT"/dashboard*.jtl "$OUT/dashboard-report" "$OUT/report-temp"
  performance/jmeter.sh -n -t performance/dashboard_metrics.jmx -q "$OUT/dashboard.properties" -j "$OUT/jmeter.log" \
    -Jthreads="${THREADS:-5}" -Jloops="${LOOPS:-20}" -JwarmupLoops="${WARMUP_LOOPS:-10}" -l "$OUT/dashboard-all.jtl"
  # 워밍업 표본을 뺀 결과로 리포트를 만든다(5.6.3의 sample_filter는 리포트 생성 중 NullPointerException이 난다)
  grep -v ',warmup-' "$OUT/dashboard-all.jtl" > "$OUT/dashboard.jtl"
  performance/jmeter.sh -g "$OUT/dashboard.jtl" -o "$OUT/dashboard-report" -j "$OUT/jmeter.log" \
    -Jjmeter.reportgenerator.temp_dir="$OUT/report-temp"
  "$PY" - "$OUT/dashboard-report/statistics.json" <<'EOF'
import json, sys
for label, s in json.load(open(sys.argv[1])).items():
    print(f"{label}: {s['sampleCount']}건 오류 {s['errorCount']}건 평균 {s['meanResTime']:.0f} ms, "
          f"90% {s['pct1ResTime']:.0f} ms, 최대 {s['maxResTime']:.0f} ms")
EOF
}

render() { NODE_PATH="${NODE_PATH:-e2e/node_modules}" node performance/dashboard_render.cjs; }

case "${1:-}" in
  prepare) prepare ;;
  api) api ;;
  render) render ;;
  all) prepare && api && render ;;
  *) echo "사용법: $0 prepare|api|render|all" >&2; exit 1 ;;
esac
