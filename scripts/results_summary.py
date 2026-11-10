"""api-tests·e2e 결과를 TC별 표(Markdown)로 바꾼다. Actions 실행 요약($GITHUB_STEP_SUMMARY)에 붙인다.

입력은 RESULTS_DIR(첫 인자)의 api.json(api-tests/conftest.py가 씀)과 e2e.json(Playwright json 리포터)이다. 없는 파일은 건너뛴다.
    python3 scripts/results_summary.py results >> "$GITHUB_STEP_SUMMARY"
"""
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

OUTCOME = {"passed": "통과", "failed": "실패", "skipped": "건너뜀"}
TC = re.compile(r"@?(TC-[A-Z]+-\d{3})")
# 다른 계층에서 실행하는 시나리오. 개수만 세고 표에는 넣지 않는다.
OTHER_LAYER = "@API 태그가 없는 시나리오"


def api_rows(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))


def e2e_rows(path: Path) -> list[dict]:
    """Playwright json 리포트의 spec을 {name, tc, outcome, reason}으로 편다. 시나리오 개요의 예시 행은 상위 이름을 붙인다."""
    rows = []

    def walk(suite: dict, parent: str) -> None:
        for spec in suite.get("specs", []):
            title = spec["title"]
            name = f"{parent} › {title}" if title.startswith("Example") else title
            tags = " ".join(spec.get("tags", [])) + " " + title
            for test in spec.get("tests", []):
                status = test.get("status")
                outcome = "failed" if status == "unexpected" else "skipped" if status == "skipped" else "passed"
                reason = next((a.get("description", "") for a in test.get("annotations", []) if a.get("type") == "skip"), "")
                rows.append({"name": TC.sub("", name).strip(), "tc": sorted(set(TC.findall(tags))), "outcome": outcome, "reason": reason})
        for child in suite.get("suites", []):
            walk(child, child.get("title", parent))

    for suite in json.loads(path.read_text(encoding="utf-8")).get("suites", []):
        walk(suite, suite.get("title", ""))
    return rows


def section(title: str, rows: list[dict]) -> list[str]:
    other = sum(1 for row in rows if row["reason"].startswith(OTHER_LAYER))
    rows = [row for row in rows if not row["reason"].startswith(OTHER_LAYER)]
    counts = Counter(row["outcome"] for row in rows)
    lines = [f"### {title}", "", " · ".join(f"{OUTCOME[key]} {counts[key]}" for key in OUTCOME)
             + (f" (다른 계층 시나리오 {other}개 제외)" if other else ""), ""]
    by_tc: dict[str, Counter] = defaultdict(Counter)
    for row in rows:
        for tc in row["tc"] or ["(TC 없음·스모크)"]:
            by_tc[tc][row["outcome"]] += 1
    if by_tc:
        lines += ["| TC | 통과 | 실패 | 건너뜀 |", "|---|---|---|---|"]
        lines += [f"| {tc} | {c['passed']} | {c['failed']} | {c['skipped']} |" for tc, c in sorted(by_tc.items())]
        lines.append("")
    failed = [row for row in rows if row["outcome"] == "failed"]
    if failed:
        lines += ["**실패**", ""] + [f"- {' '.join(row['tc'])} {row['name']}" for row in failed] + [""]
    reasons = Counter(row["reason"] for row in rows if row["outcome"] == "skipped")
    if reasons:
        lines += ["<details><summary>건너뛴 이유</summary>", "", "| 이유 | 개수 |", "|---|---|"]
        lines += [f"| {reason or '(이유 없음)'} | {count} |" for reason, count in reasons.most_common()]
        lines += ["", "</details>", ""]
    return lines


def main() -> None:
    results = Path(sys.argv[1] if len(sys.argv) > 1 else "results")
    lines = []
    for title, name, read in (("API 테스트", "api.json", api_rows), ("E2E 테스트", "e2e.json", e2e_rows)):
        if (results / name).exists():
            lines += section(title, read(results / name))
    print("\n".join(lines) if lines else "결과 파일이 없습니다(테스트가 시작되기 전에 멈췄을 수 있음).")


if __name__ == "__main__":
    main()
