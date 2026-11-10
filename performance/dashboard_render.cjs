// TC-DASH-015 대시보드 화면 표시 시간(NFR-010). 실행 방법은 performance/README.md.
// dashboard_prepare.py가 쓴 속성 파일의 기업으로 로그인한 뒤(API, 시간에 넣지 않음) /biz/admin?tab=dashboard를 열고,
// 지표 패널 제목이 모두 보일 때까지 걸린 시간을 잰다. 회차마다 새 브라우저 컨텍스트라 캐시가 빈 첫 방문이다.
// 시간에 들어가는 것: 페이지 로드 → 세션 복원(refresh) → 상품 목록 → 지표 조회(unit=week, 운영 기간 전체) → 그리기.
// e2e/의 @playwright/test를 쓴다: NODE_PATH=e2e/node_modules node performance/dashboard_render.cjs
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { chromium, devices } = require('@playwright/test');

const RUNS = Number(process.env.RUNS ?? 10);
const BASE_URL = process.env.FRONTEND_URL ?? 'http://localhost:3000';
const props = Object.fromEntries(
  readFileSync(join(__dirname, 'results/dashboard.properties'), 'utf8')
    .split('\n')
    .filter((line) => line.includes('='))
    .map((line) => [line.slice(0, line.indexOf('=')), line.slice(line.indexOf('=') + 1)]),
);
// "다 보임" = 핵심 지표 카드와 아래 패널 제목이 모두 보일 때. frontend DemandDashboard는 지표 응답이 오면 카드·추이·고객군 패널을
// 한 번에 그린다. 핵심 퍼널·가격 위치·상품 간 비교 패널은 frontend 버전이나 데이터에 따라 없을 수 있어 기다리지 않는다(같은 렌더라 시간은 같다).
const CARD = '가상 구매 전환율';
const HEADINGS = ['기간별 추이', '고객군별 반응 · 연령대 · 성별', '누가 샀나 · 연령대 × 성별 구매 전환'];

(async () => {
  const browser = await chromium.launch();
  const times = [];
  try {
    for (let run = 1; run <= RUNS; run += 1) {
      const context = await browser.newContext({ ...devices['Desktop Chrome'], baseURL: BASE_URL });
      const login = await context.request.post('/api/v1/companies/login', { data: { loginId: props.loginId, password: props.password } });
      if (!login.ok()) throw new Error(`로그인 실패 ${login.status()} ${await login.text()}`);
      const page = await context.newPage();
      const start = Date.now();
      await page.goto('/biz/admin?tab=dashboard');
      await page.getByRole('group', { name: CARD }).waitFor({ timeout: 30_000 });
      for (const name of HEADINGS) await page.getByRole('heading', { name }).waitFor({ timeout: 30_000 });
      const ms = Date.now() - start;
      times.push(ms);
      console.log(`회차 ${run}: ${ms} ms`);
      await context.close();
    }
  } finally {
    await browser.close();
  }
  const sorted = [...times].sort((a, b) => a - b);
  const avg = Math.round(times.reduce((sum, ms) => sum + ms, 0) / times.length);
  const p90 = sorted[Math.ceil(sorted.length * 0.9) - 1]; // 최근접 순위 방식
  console.log(`화면 표시 시간(${times.length}회): 평균 ${avg} ms, 90% ${p90} ms, 최소 ${sorted[0]} ms, 최대 ${sorted.at(-1)} ms`);
})();
