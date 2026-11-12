#!/usr/bin/env bash
# TC-EVT-007 이벤트 정상 수집률 측정(NFR-001). 테스트 환경이 떠 있어야 한다(docs/test-env.md). 자세한 내용은 performance/README.md.
# 매번 새 소비자·상품으로 준비 → JMeter로 동시 전송 → DB behaviorEvent와 대조. 조회·가상 구매 중 하나라도 99% 미만이면 종료 코드 1.
#   CONSUMERS(동시 소비자, 기본 5) PRODUCTS(진열 상품, 기본 3) LOOPS(소비자 1명의 반복, 기본 100) performance/events.sh
set -euo pipefail
cd "$(dirname "$0")/.."

PY=${PYTHON:-.venv/bin/python}
OUT=performance/results

"$PY" performance/events.py prepare --consumers "${CONSUMERS:-5}" --products "${PRODUCTS:-3}"
rm -f "$OUT/events.jtl"
performance/jmeter.sh -n -t performance/events_load.jmx -q "$OUT/events.properties" -j "$OUT/jmeter.log" \
  -Jloops="${LOOPS:-100}" -Jsample_variables=eventId,orderId -l "$OUT/events.jtl"
"$PY" performance/events.py check
