# TypeScript (frontend 레포, vitest-cucumber)

[SKILL.md](SKILL.md)의 규칙을 frontend 레포에서 실행하는 방법이다. Vitest와 React Testing Library가 먼저 설치돼 있어야 한다(ROC-25).

> 초안: 설치할 때 `@amiceli/vitest-cucumber` 문서로 Vite 8 호환과 아래 API 이름을 확인하고 이 파일을 고친다.

## 설치와 폴더

- 개발 의존성: `npm install -D @amiceli/vitest-cucumber`
- `.feature`: `src/features/<영역>.feature`
- 연결 코드: `.feature` 옆 `<영역>.feature.spec.tsx`

## `@todo` 제외

Vitest 설정 파일(`setupFiles`에 등록된 파일)에서 전체 설정으로 제외한다:
```ts
import { setVitestCucumberConfiguration } from '@amiceli/vitest-cucumber';

setVitestCucumberConfiguration({ excludeTags: ['todo'] });
```

## 실행

| 목적 | 명령 |
|---|---|
| 전체 (CI와 같음, `@todo` 제외) | `npm test` |
| 한 영역 | `npx vitest run src/features/dashboard.feature.spec.tsx` |

`@todo`만 실행하는 명령은 없다. red 단계에서는 해당 시나리오의 `@todo`를 지우고 그 영역 파일을 실행한다. `.feature`에 있는 시나리오나 문장을 spec에서 구현하지 않으면 실행이 실패한다.

## 연결 코드 모양

```tsx
import { describeFeature, loadFeature } from '@amiceli/vitest-cucumber';

const feature = await loadFeature('src/features/dashboard.feature');

describeFeature(feature, ({ Scenario }) => {
  Scenario('고객군 조회자가 30명 미만이면 소표본으로 표시한다', ({ Given, When, Then }) => {
    Given('상품 A의 30대 여성 고유 조회자가 29명이고', () => { /* API 응답 준비 */ });
    When('기업이 연령대×성별 반응을 조회하면', () => { /* render */ });
    Then('30대 여성 칸의 소표본 표시는 있음이다', () => { /* screen 확인 */ });
  });
});
```

- 문장은 `.feature`와 글자 하나까지 같아야 한다.
- 화면 확인은 React Testing Library의 역할·이름 기준 쿼리(`getByRole`)를 쓴다.
