"""qa 원본 test-cases/*.feature와 개발 레포 복사본을 비교하고(check), 복사본을 만든다(write).

규칙(ADR-024, test-cases/README.md):
- 레포마다 계층 태그가 맞는 시나리오만, 문장을 바꾸지 않고 복사한다.
- 원본에는 @todo가 없다. 복사본에 처음 들어가는 시나리오에는 @todo를 붙이고,
  이미 있는 시나리오는 레포의 @todo 상태(구현 여부)를 그대로 둔다.

사용 (qa 레포 루트에서):
  python3 .claude/skills/repo-audit/feature_sync.py check [--qa-ref REF] [--repo-ref REF] [레포 ...]
  python3 .claude/skills/repo-audit/feature_sync.py write [--qa-ref REF] 레포
레포 폴더는 qa 옆(../backend, ../ai, ../frontend)에 있다고 본다.
check는 git ref(기본 origin/develop)의 내용을, write는 레포 작업 트리를 읽고 쓴다.
"""

import argparse
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

QA = Path(__file__).resolve().parents[3]
WORKSPACE = QA.parent
REPOS = {
    # @API(서비스 간 통합)·@E2E는 qa 레포 api-tests/·e2e/에서 실행하므로 개발 레포로 복사하지 않는다.
    "backend": ("src/test/resources/features", {"@BE", "@DB"}),
    "ai": ("tests/features", {"@AI"}),
    "frontend": ("src/features", {"@FE"}),
}
# 레포가 확인할 수 없는 단계(test-cases/README.md 검증 계층). backend·ai에는 화면이 없고,
# frontend는 서버 응답·저장 건수를 볼 수 없다. frontend의 "저장"은 브라우저 저장일 수 있어 넣지 않는다.
UNCHECKABLE = {
    "backend": re.compile(r"화면|보인다|버튼"),
    "ai": re.compile(r"화면|보인다|버튼"),
    "frontend": re.compile(r"응답|상태 코드|\d+건"),
}
SCENARIO = re.compile(r"^\s*(Scenario|Scenario Outline|Scenario Template|Example):")
STEP = re.compile(r"^\s*(Given|When|Then|And|But)\s")
TAG_OR_COMMENT = re.compile(r"^\s*[#@]")
TC = re.compile(r"@TC-[A-Z]+-\d{3}")


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout


def read_tree(repo, ref, folder):
    """ref 시점 folder 아래 .feature 파일 {이름: 내용}. ref가 None이면 작업 트리."""
    if ref is None:
        return {p.name: p.read_text() for p in sorted((repo / folder).glob("*.feature"))}
    try:
        names = git(repo, "ls-tree", "--name-only", ref, folder + "/").split()
    except subprocess.CalledProcessError:
        return {}
    return {Path(n).name: git(repo, "show", f"{ref}:{n}") for n in names if n.endswith(".feature")}


def split(text):
    """(머리말 줄들, 시나리오 블록들). 블록은 시나리오 바로 위의 주석·태그 줄부터 다음 블록 전까지."""
    lines = text.splitlines()
    starts = []
    for i, line in enumerate(lines):
        if SCENARIO.match(line):
            j = i
            while j > 0 and TAG_OR_COMMENT.match(lines[j - 1]):
                j -= 1
            starts.append(j)
    header = lines[: starts[0]] if starts else lines
    blocks = [lines[s : (starts[k + 1] if k + 1 < len(starts) else len(lines))] for k, s in enumerate(starts)]
    for part in [header, *blocks]:
        while part and not part[-1].strip():
            part.pop()
    return header, blocks


def tags(block):
    return {t for line in block if line.strip().startswith("@") for t in line.split()}


def name(block):
    return next(line.strip() for line in block if SCENARIO.match(line))


def without_todo(block):
    out = []
    for line in block:
        if line.strip().startswith("@"):
            kept = [t for t in line.split() if t != "@todo"]
            if not kept:
                continue
            line = line[: len(line) - len(line.lstrip())] + " ".join(kept)
        out.append(line)
    return out


def with_todo(block):
    block = without_todo(block)
    for i in range(len(block) - 1, -1, -1):
        if block[i].strip().startswith("@"):
            return [*block[:i], block[i] + " @todo", *block[i + 1 :]]
    i = next(i for i, line in enumerate(block) if SCENARIO.match(line))
    indent = block[i][: len(block[i]) - len(block[i].lstrip())]
    return [*block[:i], indent + "@todo", *block[i:]]


def join(header, blocks):
    return "\n\n".join("\n".join(part) for part in [header, *blocks]) + "\n"


def expected(original, layers):
    """원본 하나에서 이 레포 계층의 (머리말, 블록들). 해당 시나리오가 없으면 None."""
    header, blocks = split(original)
    picked = [b for b in blocks if tags(b) & layers]
    return (header, picked) if picked else None


def check(repo_name, qa_ref, repo_ref):
    folder, layers = REPOS[repo_name]
    repo = WORKSPACE / repo_name
    originals = read_tree(QA, qa_ref, "test-cases")
    copies = read_tree(repo, repo_ref, folder)
    problems, todo = [], Counter()
    done = Counter()
    for fname, original in originals.items():
        exp = expected(original, layers)
        if exp is None:
            continue
        header, blocks = exp
        if fname not in copies:
            problems.append(f"{fname}: 복사본 없음 (시나리오 {len(blocks)}개)")
            continue
        c_header, c_blocks = split(copies[fname])
        if c_header != header:
            problems.append(f"{fname}: 머리말(Feature·Background)이 원본과 다름")
        c_by_name = {name(b): b for b in c_blocks}
        for b in blocks:
            c = c_by_name.pop(name(b), None)
            tc = ",".join(sorted(TC.findall(" ".join(tags(b))))) or "-"
            for line in b:
                if STEP.match(line) and UNCHECKABLE[repo_name].search(line):
                    problems.append(f"{fname}: {repo_name}가 확인할 수 없는 문장 [{tc}] {line.strip()}")
            if c is None:
                problems.append(f"{fname}: 복사 안 된 시나리오 [{tc}] {name(b)}")
            elif without_todo(c) != b:
                problems.append(f"{fname}: 문장이 원본과 다름 [{tc}] {name(b)}")
            elif "@todo" in tags(c):
                todo[tc] += 1
            else:
                done[tc] += 1
        for extra in c_by_name:
            problems.append(f"{fname}: 원본에 없는 시나리오 {extra}")
    for fname, text in copies.items():
        if fname not in originals and TC.search(text):
            problems.append(f"{fname}: 원본에 없는 파일")
    return problems, todo, done


def write(repo_name, qa_ref):
    folder, layers = REPOS[repo_name]
    repo = WORKSPACE / repo_name
    originals = read_tree(QA, qa_ref, "test-cases")
    out_dir = repo / folder
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for fname, original in originals.items():
        exp = expected(original, layers)
        if exp is None:
            continue
        header, blocks = exp
        path = out_dir / fname
        current = {}
        if path.exists():
            current = {name(b): "@todo" in tags(b) for b in split(path.read_text())[1]}
        new_blocks = [with_todo(b) if current.get(name(b), True) else b for b in blocks]
        path.write_text(join(header, new_blocks))
        written.append(path.relative_to(repo))
        if repo_name == "ai":
            # pytest-bdd는 scenarios()로 묶인 .feature만 테스트로 모은다.
            step = repo / "tests/step_defs" / f"test_{Path(fname).stem.replace('-', '_')}.py"
            if not step.exists():
                step.write_text(f'from pytest_bdd import scenarios\n\nscenarios("../features/{fname}")\n')
                written.append(step.relative_to(repo))
        if repo_name == "frontend":
            # vitest-cucumber는 spec이 loadFeature한 .feature만 실행한다. 구현할 때 이 spec에 시나리오를 채운다.
            spec = out_dir / f"{fname}.spec.tsx"
            if not spec.exists():
                spec.write_text(
                    "import { describeFeature, loadFeature } from '@amiceli/vitest-cucumber';\n"
                    "import { cleanup } from '@testing-library/react';\n"
                    "import { test } from 'vitest';\n\n"
                    f"const feature = await loadFeature('./{fname}');\n\n"
                    "// 시나리오가 모두 @todo면 describeFeature가 빈 묶음을 만들어 Vitest가 실패한다.\n"
                    "// @todo가 빠진 시나리오가 하나라도 생기면 describeFeature를 실행하고, 이 파일에 구현하지 않았으면 red가 된다.\n"
                    "if (feature.scenarii.every((scenario) => scenario.tags.has('todo'))) {\n"
                    "  test.todo(`${feature.name}: 모든 시나리오가 @todo`);\n"
                    "} else {\n"
                    "  describeFeature(feature, ({ AfterEachScenario }) => {\n"
                    "    AfterEachScenario(() => {\n      cleanup();\n    });\n  });\n}\n"
                )
                written.append(spec.relative_to(repo))
    return written


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["check", "write"])
    parser.add_argument("repos", nargs="*", default=list(REPOS), help="backend ai frontend (기본 전부)")
    parser.add_argument("--qa-ref", default="HEAD", help="qa 원본을 읽을 ref (기본 HEAD)")
    parser.add_argument("--repo-ref", default="origin/develop", help="check에서 복사본을 읽을 ref. worktree면 작업 트리")
    args = parser.parse_args()
    unknown = set(args.repos) - set(REPOS)
    if unknown:
        sys.exit(f"모르는 레포: {sorted(unknown)}")
    repo_ref = None if args.repo_ref == "worktree" else args.repo_ref
    if args.command == "write":
        if len(args.repos) != 1:
            sys.exit("write는 레포 하나만 받는다")
        for path in write(args.repos[0], args.qa_ref):
            print(f"썼음: {args.repos[0]}/{path}")
        return
    bad = False
    for repo_name in args.repos:
        problems, todo, done = check(repo_name, args.qa_ref, repo_ref)
        print(f"## {repo_name} ({args.repo_ref})")
        print(f"- 구현 완료 시나리오(@todo 없음): {sum(done.values())}  " + " ".join(f"{k}:{v}" for k, v in sorted(done.items())))
        print(f"- 남은 @todo 시나리오: {sum(todo.values())}  " + " ".join(f"{k}:{v}" for k, v in sorted(todo.items())))
        for p in problems:
            print(f"- {p}")
        bad = bad or bool(problems)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
