// auth·shopping·dashboard·ai-insight.feature의 @E2E 시나리오 연결 코드(TC-AUTH-006, TC-SHOP-013·014·016, TC-DASH-016, TC-AI-016). 시나리오 문장은 test-cases 원본 그대로다.
import { expect, type Locator, type Page } from '@playwright/test';
import type { DataTable } from 'playwright-bdd';
import { Given, When, Then } from '../fixtures';
import { addReactions, listedProductPrices, loginAs, loginCompanyWithListedProduct, type Role } from '../support';

// .feature의 이름 → 실제 화면. 화면 경로·이름은 frontend src/routes/paths.ts 기준(화면 흐름도 이름은 feature 메모 참고).
const SCREENS: Record<string, { path: string; heading: string }> = {
  '기업 대시보드': { path: '/biz/admin', heading: '기업 관리자 페이지' },
  '운영자 요청 목록': { path: '/admin', heading: '서비스 운영자 페이지' },
  장보기: { path: '/shop', heading: '장보기' },
};
const ACCESS_DENIED_SCREEN_ID = 'SCR-034';
// .feature의 상품 이름 → 시드 상품 이름(test-data/seed.sql)
const SEED_PRODUCTS: Record<string, string> = { A: 'QA 샘플 상품 A' };

Given('{word} 계정으로 로그인해 있고', async ({ context }, role: string) => {
  await loginAs(context, role as Role);
});

When('{}에 들어가면', async ({ page }, screen: string) => {
  await page.goto(SCREENS[screen].path);
});

Then('접근 권한 없음 화면이 보인다', async ({ page }) => {
  await expect(page.locator(`[data-screen-id="${ACCESS_DENIED_SCREEN_ID}"]`)).toBeVisible();
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
});

// "<화면>이 보인다"는 "주문 완료 화면에 …이 보인다" 같은 다른 문장과 겹치지 않게 화면 이름을 정확히 나열한다.
Then(/^(기업 대시보드|운영자 요청 목록|장보기)이 보인다$/, async ({ page }, screen: string) => {
  await expect(page.getByRole('heading', { level: 1, name: SCREENS[screen].heading })).toBeVisible();
  await expect(page.locator(`[data-screen-id="${ACCESS_DENIED_SCREEN_ID}"]`)).toHaveCount(0);
});

// ---- shopping.feature ----
Given('진열 중인 상품 {word}의 가격은 {}원이다', async ({ playwright, baseURL }, name: string, price: string) => {
  const prices = await listedProductPrices(playwright.request, baseURL!);
  expect(prices[SEED_PRODUCTS[name]]).toBe(Number(price.replaceAll(',', '')));
});

Given('소비자 {word}이 로그인해 있고', async ({ context }, _consumer: string) => {
  await loginAs(context, '소비자');
});

When('{word}이 상품 {word}를 {int}개 바로 구매하면', async ({ page }, _consumer: string, name: string, quantity: number) => {
  const productName = SEED_PRODUCTS[name];
  await page.goto('/shop');
  await page.getByRole('link', { name: new RegExp(productName) }).first().click();
  await expect(page.getByRole('heading', { level: 1, name: productName })).toBeVisible();
  for (let count = 1; count < quantity; count += 1) {
    await page.getByRole('button', { name: '수량 늘리기' }).first().click();
  }
  await page.getByRole('button', { name: /바로 (가상 )?구매/ }).click();
  const dialog = page.getByRole('dialog', { name: '가상 주문·결제' });
  await dialog.getByRole('checkbox', { name: /가상 결제임을 확인했습니다/ }).check();
  await dialog.getByRole('button', { name: /가상 결제하기$/ }).click();
});

Then('주문 완료 화면에 실제 지출 {int}원이 보인다', async ({ page }, amount: number) => {
  const complete = page.getByRole('dialog', { name: '가상 주문이 완료됐어요' });
  await expect(complete.getByText('실제로 나간 돈').locator('xpath=..')).toContainText(`${amount.toLocaleString('ko-KR')}원`);
  await expect(complete.getByText('실제로 결제되거나 배송되지 않아요.')).toBeVisible();
});

// ---- 모바일·키보드(TC-SHOP-013·014, NFR-011·012) ----
Given('화면 너비가 {int}px이고', async ({ page }, width: number) => {
  await page.setViewportSize({ width, height: 780 });
});

/** Tab만 눌러 target에 포커스를 옮긴다. 마우스·focus()를 쓰지 않는다. 화면 요소 수보다 넉넉한 횟수 안에 닿지 못하면 실패한다. */
async function tabTo(page: Page, target: Locator, maxPresses = 80) {
  for (let count = 0; count < maxPresses; count += 1) {
    if (await target.evaluate((el) => el === document.activeElement).catch(() => false)) return;
    await page.keyboard.press('Tab');
  }
  throw new Error(`Tab ${maxPresses}번 안에 포커스가 닿지 않음: ${target}`);
}

When('{word}이 키보드만으로 상품 {word}를 {int}개 바로 구매하면', async ({ page }, _consumer: string, name: string, quantity: number) => {
  const productName = SEED_PRODUCTS[name];
  await page.goto('/shop');
  await tabTo(page, page.getByRole('link', { name: new RegExp(productName) }).first());
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { level: 1, name: productName })).toBeVisible();
  for (let count = 1; count < quantity; count += 1) {
    await tabTo(page, page.getByRole('button', { name: '수량 늘리기' }).first());
    await page.keyboard.press('Enter');
  }
  await tabTo(page, page.getByRole('button', { name: /바로 (가상 )?구매/ }));
  await page.keyboard.press('Enter');
  const dialog = page.getByRole('dialog', { name: '가상 주문·결제' });
  await tabTo(page, dialog.getByRole('checkbox', { name: /가상 결제임을 확인했습니다/ }));
  await page.keyboard.press('Space');
  await tabTo(page, dialog.getByRole('button', { name: /가상 결제하기$/ }));
  await page.keyboard.press('Enter');
});

// ---- dashboard.feature (TC-DASH-016) ----
const DASHBOARD_PATH = '/biz/admin?tab=dashboard';

// 진열일은 운영자 승인 시각이라 API로 정할 수 없다(api-tests는 DB로 앞당긴다). 포커스·키보드 확인에는 진열일이 영향을 주지 않아 오늘 진열한 상품을 쓴다.
// 대시보드에 추이가 보이도록 소비자 한 명의 상세 조회를 넣는다(조회자가 없으면 추이 대신 수집 데이터 없음 안내가 보인다).
Given('기업 {word}의 상품 {word}가 {}부터 진열 중이다', async ({ context, playwright, baseURL }, _company: string, _product: string, _since: string) => {
  const product = await loginCompanyWithListedProduct(context, playwright.request, baseURL!);
  await addReactions(playwright.request, baseURL!, product, 1, 0);
  dashboardProducts.set(context, product);
});
const dashboardProducts = new WeakMap<object, { id: string; name: string; price: number }>();

// backend 시계는 바꿀 수 없다. 포커스·키보드 시나리오는 날짜에 따라 결과가 달라지지 않아 그대로 진행한다(api-tests의 "오늘이 ~이고"와 같은 이유).
Given('오늘이 {}이고', async ({}, _day: string) => {});

Given('기업 {word}가 상품 {word}의 대시보드 화면을 보고 있고', async ({ page, context }, _company: string, _product: string) => {
  const product = dashboardProducts.get(context);
  if (!product) throw new Error('배경에서 진열한 상품이 없음');
  await page.goto(DASHBOARD_PATH);
  await expect(page.getByRole('heading', { name: product.name })).toBeVisible();
  await expect(page.getByRole('group', { name: '추이 단위' })).toBeVisible();
});

// 시작 위치를 정하는 준비 단계라 focus()로 둔다. 확인하는 동작(Tab·Enter)은 키보드로만 한다.
const FOCUS_START: Record<string, (page: Page) => Locator> = {
  '상품 선택 칸': (page) => page.getByLabel('상품', { exact: true }),
  '주별 버튼': (page) => page.getByRole('group', { name: '추이 단위' }).getByRole('button', { name: '주별' }),
};
Given('포커스가 {} 있고', async ({ page }, where: string) => {
  const target = FOCUS_START[where.replace(/에$/, '')];
  if (!target) throw new Error(`연결 코드에 없는 시작 위치: ${where}`);
  await target(page).focus();
});

/** 지금 포커스된 요소의 이름(선택 칸은 레이블, 버튼은 글자)과 포커스 표시(outline·box-shadow) 여부 */
async function focusedInfo(page: Page) {
  return page.evaluate(() => {
    const el = document.activeElement as HTMLElement | null;
    if (!el) return { name: '', ring: false };
    const name = (el instanceof HTMLSelectElement ? el.labels?.[0]?.textContent : el.textContent)?.trim() ?? '';
    const style = getComputedStyle(el);
    const ring = (style.outlineStyle !== 'none' && parseFloat(style.outlineWidth) > 0) || style.boxShadow !== 'none';
    return { name, ring };
  });
}
const focusTrail = new WeakMap<object, { name: string; ring: boolean }[]>();

When('Tab 키를 {int}번 누르면', async ({ page }, presses: number) => {
  const trail: { name: string; ring: boolean }[] = [];
  for (let count = 0; count < presses; count += 1) {
    await page.keyboard.press('Tab');
    trail.push(await focusedInfo(page));
  }
  focusTrail.set(page, trail);
});

Then('포커스는 기간 선택 칸, 일별 버튼, 주별 버튼 순서로 옮겨 가고', async ({ page }) => {
  expect((focusTrail.get(page) ?? []).map((step) => step.name)).toEqual(['기간', '일별', '주별']);
});

Then('포커스가 간 요소마다 포커스 표시가 보인다', async ({ page }) => {
  const trail = focusTrail.get(page) ?? [];
  expect(trail.length).toBeGreaterThan(0);
  expect(trail.filter((step) => !step.ring)).toEqual([]);
});

When('Enter 키를 누르면', async ({ page }) => {
  await page.keyboard.press('Enter');
});

Then('주별 버튼이 눌린 상태가 되고 주별 추이가 보인다', async ({ page }) => {
  await expect(page.getByRole('group', { name: '추이 단위' }).getByRole('button', { name: '주별' })).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByText('주 단위 · 월요일 시작')).toBeVisible();
});

// ---- ai-insight.feature (TC-AI-016) ----
// 배경 표의 값대로 실제 API로 반응을 만든다. 고유 조회자 수만큼 소비자가 상세를 보고, 고유 가상 구매자 수만큼 1개씩 산다.
// 전환율 행은 두 값에서 나오는 결과라 표의 값과 맞는지만 확인한다.
Given('상품 A의 집계 결과가 다음과 같고', async ({ context, playwright, baseURL }, table: DataTable) => {
  const values = Object.fromEntries(table.hashes().map((row) => [row['지표'], Number(row['값'])]));
  const viewers = values['고유 조회자 수'];
  const buyers = values['고유 가상 구매자 수'];
  expect(Math.round((buyers / viewers) * 1000) / 10).toBe(values['가상 구매 전환율(%)']);
  const product = await loginCompanyWithListedProduct(context, playwright.request, baseURL!);
  await addReactions(playwright.request, baseURL!, product, viewers, buyers);
  dashboardProducts.set(context, product);
});

// Test env의 ai는 LLM mock이라 인사이트가 실패하지 않는다(docs/test-env.md). 실패 상황만 브라우저에서 만든다:
// 작업 조회(GET /api/v1/ai-jobs/{jobId}) 응답을 backend가 실패 때 주는 모양(200 + status FAILED + error INSIGHT_FAILED)으로 바꾼다.
// 인사이트 접수·대시보드 지표 등 나머지 요청은 실제 backend로 간다.
async function failInsightJobs(page: Page) {
  await page.route('**/api/v1/ai-jobs/*', async (route) => {
    const jobId = new URL(route.request().url()).pathname.split('/').pop();
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        jobId, type: 'insight', status: 'FAILED', traceId: 'qa-e2e-failed-trace', createdAt: new Date().toISOString(),
        error: { code: 'INSIGHT_FAILED', message: '리포트를 만들지 못했어요. 잠시 뒤 다시 시도해 주세요.' },
      }),
    });
  });
}
Given('상품 A의 AI 인사이트 작업이 실패하고', async ({ page }) => failInsightJobs(page));
// 대시보드 지표는 인사이트 작업과 따로 계산된다. 실패한 작업이 있는 상태를 만들려고 같은 실패 응답을 둔다.
Given('상품 A의 AI 인사이트 작업이 실패했고', async ({ page }) => failInsightJobs(page));

When('기업 {word}가 상품 {word}의 AI 인사이트 탭에서 리포트 만들기를 누르면', async ({ page, context }, _company: string, _product: string) => {
  const product = dashboardProducts.get(context);
  if (!product) throw new Error('배경에서 진열한 상품이 없음');
  await page.goto('/biz/admin?tab=insights');
  await expect(page.getByRole('heading', { name: product.name })).toBeVisible();
  await page.getByRole('button', { name: '리포트 만들기' }).click();
});

Then('{string}가 보이고', async ({ page }, text: string) => {
  await expect(page.getByText(text).first()).toBeVisible({ timeout: 10_000 });
});

Then('{string} 링크가 보인다', async ({ page }, name: string) => {
  await expect(page.getByRole('link', { name })).toHaveAttribute('href', /tab=dashboard/);
});

When('기업 {word}가 상품 {word}의 대시보드 화면을 열면', async ({ page, context }, _company: string, _product: string) => {
  const product = dashboardProducts.get(context);
  if (!product) throw new Error('배경에서 진열한 상품이 없음');
  await page.goto(DASHBOARD_PATH);
  await expect(page.getByRole('heading', { name: product.name })).toBeVisible();
});

// 화면의 고유 조회자 카드 이름은 "조회한 사람 (표본 수)"다(frontend 연결 코드와 같다).
Then('고유 조회자 자리에 {int}명이 보이고', async ({ page }, viewers: number) => {
  await expect(page.getByRole('group', { name: '조회한 사람 (표본 수)' })).toContainText(`${viewers.toLocaleString('ko-KR')}명`);
});

Then('가상 구매 전환율 자리에 {}가 보인다', async ({ page }, rate: string) => {
  await expect(page.getByRole('group', { name: '가상 구매 전환율' })).toContainText(rate);
});
