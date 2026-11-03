// auth.feature·shopping.feature의 @E2E 시나리오 연결 코드(TC-AUTH-006, TC-SHOP-016). 시나리오 문장은 test-cases 원본 그대로다.
import { expect } from '@playwright/test';
import { Given, When, Then } from '../fixtures';
import { listedProductPrices, loginAs, type Role } from '../support';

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
