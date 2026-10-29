# TypeScript (frontend 레포, vitest-cucumber)

[SKILL.md](SKILL.md)의 규칙을 frontend 레포에서 실행하는 방법이다. Vitest 5 + React Testing Library + jsdom 위에서 `@amiceli/vitest-cucumber` 8.x로 실행한다.

## 설치와 폴더

- 개발 의존성: `npm install -D @amiceli/vitest-cucumber` (8.x, Vitest 5용)
- `.feature`: `src/features/<영역>.feature`
- 연결 코드: 같은 폴더의 `<영역>.feature.spec.tsx`. 이름이 `.spec.tsx`로 끝나야 Vitest가 모은다.

## `@todo` 제외와 화면 정리

`src/test/setup.ts`(Vitest `setupFiles`):
```ts
import {
  getVitestCucumberConfiguration,
  setVitestCucumberConfiguration,
} from '@amiceli/vitest-cucumber';

// .feature.spec 파일은 단계마다 테스트가 따로 돌아서, 단계마다 정리하면 앞 단계에서 그린 화면이 사라진다.
afterEach((context) => {
  if (context.task.file.name.includes('.feature.spec.')) return;
  cleanup();
});

setVitestCucumberConfiguration({ ...getVitestCucumberConfiguration(), excludeTags: ['todo'] });
```

- vitest-cucumber는 Given·When·Then 단계를 **각각 별도 테스트**로 실행한다. 그래서 `.feature.spec` 파일은 전역 `cleanup`을 건너뛰고, spec 안에서 `AfterEachScenario`로 시나리오가 끝날 때 정리한다(아래 예시).
- `setVitestCucumberConfiguration`은 설정 전체를 받으므로 기존 설정을 펼친 뒤 `excludeTags`만 바꾼다.

## 실행

| 목적 | 명령 |
|---|---|
| 전체 (CI와 같음, `@todo` 제외) | `npm test` |
| 한 영역 | `npx vitest run src/features/auth.feature.spec.tsx` |
| spec 뼈대 만들기 | `npx @amiceli/vitest-cucumber --feature src/features/auth.feature --spec src/features/auth.feature.spec.tsx` 후 Prettier 적용 |

- `@todo`만 실행하는 명령은 없다. red 단계에서는 해당 시나리오의 `@todo`를 지우고 그 영역 파일을 실행한다.
- `.feature`에 있는데 spec에서 구현하지 않은 시나리오는 `ScenarioNotCalledError: Scenario: ... was not called`로, 빠진 단계는 `... was not called`로 실패한다. 이것이 red다.

## 시나리오가 모두 `@todo`인 spec

QA가 `.feature`를 처음 복사할 때 spec 뼈대도 함께 만든다(qa `repo-audit`). 시나리오가 모두 `@todo`면 `describeFeature`가 빈 묶음을 만들어 Vitest가 "No test found in suite"로 실패하므로, 뼈대는 그때 `test.todo`만 남긴다.

```tsx
const feature = await loadFeature('./auth.feature');

if (feature.scenarii.every((scenario) => scenario.tags.has('todo'))) {
  test.todo(`${feature.name}: 모든 시나리오가 @todo`);
} else {
  describeFeature(feature, ({ AfterEachScenario }) => {
    AfterEachScenario(() => {
      cleanup();
    });
    // 여기에 @todo를 지운 시나리오를 구현한다
  });
}
```

`@todo`를 하나 지우면 `describeFeature`가 실행되고, 그 시나리오를 아직 구현하지 않았으면 red가 된다. 모든 시나리오를 구현하면 `if` 분기를 지워도 된다.

## 연결 코드 모양

```tsx
import { describeFeature, loadFeature } from '@amiceli/vitest-cucumber';
import { cleanup, render, screen } from '@testing-library/react';
import { expect } from 'vitest';

// spec 파일 기준 상대 경로
const feature = await loadFeature('./auth.feature');

describeFeature(feature, ({ AfterEachScenario, Scenario, ScenarioOutline }) => {
  AfterEachScenario(() => {
    cleanup();
  });

  ScenarioOutline(
    '계정 유형에 맞지 않는 화면에 들어가면 접근 권한 없음 화면을 보여준다',
    ({ Given, When, Then }, variables) => {
      Given('<역할> 계정으로 로그인해 있고', () => { /* variables['역할']로 인증 상태 준비 */ });
      When('<화면>에 들어가면', () => { /* render */ });
      Then('접근 권한 없음 화면이 보인다', () => {
        expect(screen.getByRole('heading', { name: '접근 권한 없음' })).toBeInTheDocument();
      });
    },
  );
});
```

- 시나리오 이름과 단계 문장은 `.feature`와 글자 하나까지 같아야 한다. `Scenario Outline`은 `ScenarioOutline`으로 쓰고 `<변수>`는 그대로 둔다.
- 화면 확인은 React Testing Library의 역할·이름 기준 쿼리(`getByRole`)를 쓴다.
