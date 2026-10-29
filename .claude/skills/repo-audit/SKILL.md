---
name: repo-audit
description: qa 레포에서 개발 레포(backend·ai·frontend)를 가로질러 BDD 시나리오 동기화·진행률·실행 환경·CI·PR을 검수하고, 새 시나리오가 생기면 복사본을 최신화한다. "레포 검수", "시나리오 최신화·복사", "RTM 갱신할 것", "각 레포 상황" 요청이나 /repo-audit에 사용한다.
argument-hint: [sync 레포]
---

# 레포 검수

qa 원본 `test-cases/*.feature`(ADR-024)를 기준으로 개발 레포를 점검한다. 개발 레포 안의 테스트 품질 점검은 각 레포의 `/bdd-test check`가 맡고, 이 스킬은 레포 사이의 일치·진행 상황을 본다.

도구: [feature_sync.py](feature_sync.py) (표준 라이브러리만 씀). 레포는 qa 옆 폴더(`../backend`, `../ai`, `../frontend`)에 있다고 본다.

| 레포 | `.feature` 위치 | 받는 계층 태그 |
|---|---|---|
| backend | `src/test/resources/features/` | `@BE` `@DB` |
| ai | `tests/features/` (+ `tests/step_defs/test_<영역>.py`의 `scenarios()`) | `@AI` |
| frontend | `src/features/` | `@FE` |

`@API`·`@E2E`는 qa 레포 `api-tests/`·`e2e/`에서 실행하므로 개발 레포로 복사하지 않는다.

## 검수 (`/repo-audit`)

코드와 문서는 고치지 않는다. 아래를 **모두** 확인하고, 확인하지 못한 항목은 이유와 함께 보고한다.

1. **최신 상태 받기**: 레포마다 `git -C ../<레포> fetch -q origin`. qa도 `git fetch -q origin`.
2. **시나리오 동기화**: `python3 .claude/skills/repo-audit/feature_sync.py check --qa-ref origin/develop`. 레포별로 다음을 읽는다.
   - 복사본 없음·복사 안 된 시나리오: 최신화 대상
   - 문장이 원본과 다름·원본에 없는 시나리오: 개발 레포가 문장을 바꿨거나 원본이 바뀐 것. 어느 쪽인지 `git log`로 확인
   - 확인할 수 없는 문장: 원본 시나리오에 그 레포 계층이 확인할 수 없는 단계(backend·ai의 화면 문장, frontend의 응답·건수 문장)가 있다. 원본을 계층별 시나리오로 나눌 후보다(`test-cases/README.md` 검증 계층)
   - 남은 `@todo`·구현 완료 수(TC별)
3. **실행 환경**: `git -C ../<레포> show origin/develop:<파일>`로 bdd-test 스킬(`.claude/skills/bdd-test/SKILL.md`), `@todo` 제외 설정(backend `build.gradle`의 `cucumber.filter.tags`, ai `pyproject.toml`의 `-m 'not todo'`, frontend 설정 파일의 `excludeTags`)이 있는지 본다.
4. **`@todo` 규칙**: `git -C ../<레포> log origin/develop -p -S '@todo' -- '*.feature'`에서 한 번 지운 `@todo`를 다시 붙인 커밋이 있는지 본다.
5. **RTM**: 계층 레포 모두에서 `@todo`가 빠진 TC를 찾고, `docs/rtm.csv`에서 그 TC가 연결된 행의 `status`가 `통과`가 아니면 갱신 후보로 적는다. 원본에 시나리오가 있는데 `status`가 `미작성`인 행도 적는다.
6. **CI·PR**: `gh run list -R Rocket-Boyzz/<레포> --branch develop --limit 1`로 develop 최신 CI, `gh pr list -R Rocket-Boyzz/<레포>`로 열린 PR과 리뷰 상태. PR 본문의 `TC 시나리오 없음:` 줄을 모은다(시나리오 추가 후보).

**보고 형식**
- 레포별 표: 실행 환경 / 복사 상태 / 남은 `@todo` / 구현 완료 / develop CI
- QA 할 일: 최신화할 레포, RTM 갱신 후보 행, 시나리오를 추가할 `TC 시나리오 없음` 항목, 확인할 PR
- 확인하지 못한 항목과 이유

## 최신화 (`/repo-audit sync <레포>`)

원본에 새 시나리오가 생겼거나 바뀌었을 때 개발 레포 복사본을 맞춘다.

1. 검수 2번으로 차이를 확인한다. "문장이 원본과 다름"이 개발 레포 쪽 변경이면 최신화 전에 사용자에게 알린다.
2. 개발 레포에서 Jira 키가 있는 작업 브랜치를 최신 develop에서 만든다(`git-convention`). 키가 없으면 사용자에게 묻는다.
3. `python3 .claude/skills/repo-audit/feature_sync.py write <레포> --qa-ref origin/develop`
   - 새 시나리오에는 `@todo`가 붙고, 이미 구현된 시나리오(`@todo` 없음)는 그대로 둔다.
   - ai는 `scenarios()`를 부르는 `tests/step_defs/test_<영역>.py`가 없으면 만든다.
4. 레포 테스트를 실행해 `@todo` 시나리오가 빠진 채 통과하는지 확인하고, `check --repo-ref worktree <레포>`로 차이가 없는지 확인한다.
5. 커밋·PR을 올린다. PR 본문에 추가·변경된 TC ID를 적는다.
