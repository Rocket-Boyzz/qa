import { mkdirSync, rmSync } from 'node:fs';
import { defineConfig, devices } from '@playwright/test';
import { defineBddConfig } from 'playwright-bdd';

// fixtures.ts webMetrics가 덧붙이는 web.jsonl을 실행마다 새로 쓴다. 워커(TEST_WORKER_INDEX 있음)도 이 설정을 읽으므로 메인 프로세스에서만 지운다.
if (process.env.RESULTS_DIR && !process.env.TEST_WORKER_INDEX) {
  mkdirSync(process.env.RESULTS_DIR, { recursive: true });
  rmSync(`${process.env.RESULTS_DIR}/web.jsonl`, { force: true });
}

// qa 원본 test-cases/*.feature에서 @E2E 시나리오만 읽는다(복사하지 않음). 개발 레포 복사본 기준 skip 규칙은 fixtures.ts.
const testDir = defineBddConfig({
  features: '../test-cases/*.feature',
  featuresRoot: '../test-cases',
  steps: ['steps/*.ts', 'fixtures.ts'],
  // 연결 코드가 하나도 없는 시나리오에도 skip 규칙(fixtures.ts)이 적용되게 모든 생성 파일이 같은 test를 쓴다.
  importTestFrom: 'fixtures.ts',
  tags: '@E2E',
  // 연결 코드(steps)가 없어도 생성은 되게 하고 실행할 때 실패시킨다. frontend가 구현한(@todo 없는) 시나리오에 QA 연결 코드가 빠지면 실패 신호가 되고,
  // @todo이거나 복사본에 없는 시나리오는 fixtures.ts가 단계 실행 전에 skip한다.
  missingSteps: 'fail-on-run',
});

export default defineConfig({
  testDir,
  // 시나리오마다 새 계정을 가입시키므로 서로 간섭하지 않는다. 다만 환경이 작아(runner 2코어) 순서대로 실행한다.
  workers: 1,
  // dev 서버(실제 LLM·네이버 조회)는 느려서 워크플로가 E2E_TIMEOUT_MS로 늘린다.
  timeout: Number(process.env.E2E_TIMEOUT_MS ?? 30_000),
  // RESULTS_DIR가 있으면 결과를 e2e.json으로 남긴다. scripts/results_summary.py가 TC별 표로 바꿔 Actions 실행 요약에 붙인다.
  reporter: [['list'], ['html', { open: 'never' }], ...(process.env.RESULTS_DIR ? [['json', { outputFile: `${process.env.RESULTS_DIR}/e2e.json` }] as const] : [])],
  use: {
    // docker-compose.test.yml의 frontend(nginx). /api/*는 거기서 backend로 넘어가므로 브라우저는 이 주소만 쓴다.
    baseURL: process.env.FRONTEND_URL ?? 'http://localhost:3000',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
});
