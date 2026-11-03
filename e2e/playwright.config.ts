import { defineConfig, devices } from '@playwright/test';
import { defineBddConfig } from 'playwright-bdd';

// qa 원본 test-cases/*.feature에서 @E2E 시나리오만 읽는다(복사하지 않음). 개발 레포 복사본 기준 skip 규칙은 fixtures.ts.
const testDir = defineBddConfig({
  features: '../test-cases/*.feature',
  featuresRoot: '../test-cases',
  steps: ['steps/*.ts', 'fixtures.ts'],
  tags: '@E2E',
  // 연결 코드(steps)가 아직 없는 시나리오는 실패시키지 않고 건너뛴다. 연결 코드를 쓰면 저절로 실행된다.
  missingSteps: 'skip-scenario',
});

export default defineConfig({
  testDir,
  // 시나리오마다 새 계정을 가입시키므로 서로 간섭하지 않는다. 다만 환경이 작아(runner 2코어) 순서대로 실행한다.
  workers: 1,
  timeout: 30_000,
  reporter: [['list'], ['html', { open: 'never' }]],
  use: {
    // docker-compose.test.yml의 frontend(nginx). /api/*는 거기서 backend로 넘어가므로 브라우저는 이 주소만 쓴다.
    baseURL: process.env.FRONTEND_URL ?? 'http://localhost:3000',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
});
