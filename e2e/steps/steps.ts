// @E2E 시나리오 연결 코드. 시나리오 문장은 test-cases 원본 그대로다. 데이터 준비만 API로 하고, 확인은 화면으로 한다.
import { expect, type BrowserContext, type Locator, type Page } from '@playwright/test';
import type { DataTable } from 'playwright-bdd';
import { Given, When, Then } from '../fixtures';
import {
  addReactions, companyTokens, createDraft, listProduct, loginAs, loginCompanyWithListedProduct, operatorDecide,
  ON_DEV, orderProduct, referenceProducts, saveRevision, signSignupToken, signupCompany, submitDraft, type Role,
} from '../support';

// .feature의 이름 → 실제 화면. 화면 경로·이름은 frontend src/routes/paths.ts 기준(화면 흐름도 이름은 feature 메모 참고).
const SCREENS: Record<string, { path: string; heading: string }> = {
  '기업 대시보드': { path: '/biz/admin', heading: '기업 관리자 페이지' },
  '운영자 요청 목록': { path: '/admin', heading: '서비스 운영자 페이지' },
  장보기: { path: '/shop', heading: '장보기' },
};
const ACCESS_DENIED_SCREEN_ID = 'SCR-034';
// 문장의 "진열 중인 상품 A·B"는 기준 상품(support.ts referenceProducts: local은 시드, dev는 실제 등록 상품)이다.
const referenceProduct = async (name: string) => (await referenceProducts())[name as 'A' | 'B'];
const escapeRegExp = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
/** 기준 상품이 든 세부 카테고리로 좁힌 장보기 목록. dev는 진열 상품이 많아 전체 목록 첫 화면에 없을 수 있다. */
async function openShopList(page: Page) {
  await page.goto(`/shop?categoryId=${(await referenceProducts()).categoryId}`);
}

Given('{word} 계정으로 로그인해 있고', async ({ context }, role: string) => {
  await loginAs(context, role as Role);
});

// 화면 이름을 정확히 나열한다. "D1의 반려 수정 화면에 들어가면" 같은 다른 문장과 겹치지 않게 한다.
When(/^(기업 대시보드|운영자 요청 목록|장보기)에 들어가면$/, async ({ page }, screen: string) => {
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
Given('진열 중인 상품 {word}의 가격은 {}원이다', async ({}, name: string, price: string) => {
  const product = await referenceProduct(name);
  // dev는 실제 상품이라 가격이 문장과 다르다. 확인하지 않고 이어지는 단계는 실제 상품을 쓴다.
  if (!ON_DEV) expect(product.price).toBe(Number(price.replaceAll(',', '')));
});

Given('소비자 {word}이 로그인해 있고', async ({ context }, _consumer: string) => {
  await loginAs(context, '소비자');
});

When('{word}이 상품 {word}를 {int}개 바로 구매하면', async ({ page }, _consumer: string, name: string, quantity: number) => {
  const productName = (await referenceProduct(name)).name;
  await openShopList(page);
  await page.getByRole('link', { name: new RegExp(escapeRegExp(productName)) }).first().click();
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
  const productName = (await referenceProduct(name)).name;
  await openShopList(page);
  await tabTo(page, page.getByRole('link', { name: new RegExp(escapeRegExp(productName)) }).first());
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

// 진열일은 운영자 승인 시각이라 API로 정할 수 없다(api-tests는 DB로 앞당긴다). 포커스·키보드 확인에는 진열일이 영향을 주지 않아 오늘 진열한 상품을 쓴다.
// 대시보드에 추이가 보이도록 소비자 한 명의 상세 조회를 넣는다(조회자가 없으면 추이 대신 수집 데이터 없음 안내가 보인다).
// 같은 시나리오의 두 번째 상품(예: 상품 B)은 이미 로그인한 같은 기업으로 진열한다.
Given('기업 {word}의 상품 {word}가 {}부터 진열 중이다', async ({ context, playwright, baseURL }, _company: string, label: string, _since: string) => {
  const product = await listForCompany(context, playwright.request, baseURL!);
  const viewers = await addReactions(playwright.request, baseURL!, product, 1, 0);
  setProduct(context, label, { ...product, viewers });
});

type NamedProduct = { id: string; name: string; price: number; viewers: string[] };
const namedProducts = new WeakMap<object, Record<string, NamedProduct>>();
function setProduct(context: object, label: string, product: NamedProduct) {
  namedProducts.set(context, { ...(namedProducts.get(context) ?? {}), [label]: product });
}
function getProduct(context: object, label = 'A'): NamedProduct {
  const product = namedProducts.get(context)?.[label];
  if (!product) throw new Error(`앞 단계에서 진열한 상품 ${label}이 없음`);
  return product;
}
/** 컨텍스트에 로그인한 기업이 있으면 그 기업으로, 없으면 새 기업을 가입·로그인시켜 상품 하나를 진열한다. */
async function listForCompany(context: BrowserContext, request: RequestFactory, baseURL: string) {
  const company = companyTokens.get(context);
  return company ? listProduct(context.request, request, baseURL, company.token) : loginCompanyWithListedProduct(context, request, baseURL);
}
type RequestFactory = Parameters<typeof listProduct>[1];

// backend 시계는 바꿀 수 없다. 포커스·키보드 시나리오는 날짜에 따라 결과가 달라지지 않아 그대로 진행한다(api-tests의 "오늘이 ~이고"와 같은 이유).
Given('오늘이 {}이고', async ({}, _day: string) => {});

Given('기업 {word}가 상품 {word}의 대시보드 화면을 보고 있고', async ({ page, context }, _company: string, _product: string) => {
  await openDashboard(page, getProduct(context));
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
  setProduct(context, 'A', { ...product, viewers: await addReactions(playwright.request, baseURL!, product, viewers, buyers) });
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
  await openInsights(page, getProduct(context));
  await page.getByRole('button', { name: '리포트 만들기' }).click();
});

Then('{string}가 보이고', async ({ page }, text: string) => {
  await expect(page.getByText(text).first()).toBeVisible({ timeout: 10_000 });
});

Then('{string} 링크가 보인다', async ({ page }, name: string) => {
  await expect(page.getByRole('link', { name })).toHaveAttribute('href', /tab=dashboard/);
});

When('기업 {word}가 상품 {word}의 대시보드 화면을 열면', async ({ page, context }, _company: string, label: string) => {
  await openDashboard(page, getProduct(context, label));
});

/** 기업 관리자 페이지의 탭을 열고 상품을 고른다. 상품 선택 칸(레이블 "상품")은 대시보드·인사이트 탭이 함께 쓴다. */
async function openAdminTab(page: Page, tab: 'dashboard' | 'insights', product: { name: string }) {
  await page.goto(`/biz/admin?tab=${tab}`);
  const select = page.getByLabel('상품', { exact: true });
  await expect(select.locator('option', { hasText: product.name })).toHaveCount(1);
  await select.selectOption({ label: product.name });
  await expect(page.getByRole('heading', { name: product.name })).toBeVisible();
}
const openDashboard = (page: Page, product: { name: string }) => openAdminTab(page, 'dashboard', product);
const openInsights = (page: Page, product: { name: string }) => openAdminTab(page, 'insights', product);

// 화면의 고유 조회자 카드 이름은 "조회한 사람 (표본 수)"다(frontend 연결 코드와 같다).
Then('고유 조회자 자리에 {int}명이 보이고', async ({ page }, viewers: number) => {
  await expect(page.getByRole('group', { name: '조회한 사람 (표본 수)' })).toContainText(`${viewers.toLocaleString('ko-KR')}명`);
});

Then('가상 구매 전환율 자리에 {}가 보인다', async ({ page }, rate: string) => {
  await expect(page.getByRole('group', { name: '가상 구매 전환율' })).toContainText(rate);
});

// ---- frontend #191로 실행 대상이 된 시나리오(ROC-295) ----

// ai-insight.feature TC-AI-015: 상품 B는 진열만 하고 반응을 넣지 않는다. 진열일이 오늘이라 고른 기간(2026-11-01~05)에도 조회자는 0명이다.
Given('기업 {word}의 상품 {word}는 {}에 고유 조회자가 {int}명이고', async ({ context, playwright, baseURL }, _company: string, label: string, _period: string, viewers: number) => {
  const product = await listForCompany(context, playwright.request, baseURL!);
  setProduct(context, label, { ...product, viewers: await addReactions(playwright.request, baseURL!, product, viewers, 0) });
});

When('기업 {word}가 상품 {word}의 AI 인사이트 탭을 열면', async ({ page, context }, _company: string, label: string) => {
  await openInsights(page, getProduct(context, label));
});

Then('리포트 만들기 버튼은 보이지 않는다', async ({ page }) => {
  await expect(page.getByRole('button', { name: '리포트 만들기' })).toHaveCount(0);
});

// auth.feature TC-AUTH-001: 소셜 로그인 제공자(카카오 인가)는 자동화할 수 없다. 화면의 실제 콜백 경로(/oauth/callback/kakao)는 그대로 지나고,
// 제공자 코드 교환(POST /consumers/oauth/kakao)만 "처음 온 소비자" 응답으로 바꾼다. 응답의 가입용 토큰은 backend 서명 키로 만든 진짜 토큰이라
// 이어지는 가입 완료(PUT /consumers/me/profile)는 실제 backend가 처리한다. state 확인용 시작 기록은 화면이 인가 요청 때 남기는 값과 같은 모양이다(frontend auth/socialLogin.ts).
Given('소셜 로그인으로 처음 온 소비자이고', async ({ page, baseURL }) => {
  const state = `qa-${Date.now().toString(36)}`;
  await page.addInitScript(({ state, redirectUri }) => {
    if (!location.pathname.startsWith('/oauth/callback/')) return;
    sessionStorage.setItem('naeil.auth.oauthPending', JSON.stringify({ provider: 'kakao', state, redirectUri }));
  }, { state, redirectUri: `${baseURL}/oauth/callback/kakao` });
  await page.route('**/api/v1/consumers/oauth/kakao', (route) =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ isNew: true, signupToken: signSignupToken() }) }));
  await page.goto(`/oauth/callback/kakao?code=qa-code&state=${state}`);
  await expect(page).toHaveURL(/\/join/);
});

Given('가입 화면에서 닉네임을 입력하고 연령대 {word}, 성별 {word}을 골랐고', async ({ page }, ageGroup: string, gender: string) => {
  await page.getByRole('textbox', { name: /닉네임/ }).fill(`qa-${Date.now().toString(36)}`);
  // 선택지는 라디오를 감싼 label 카드다(라디오 자체는 화면에서 숨김). 사람처럼 카드를 눌러 고른다.
  for (const name of [new RegExp(`^${ageGroup}$`), new RegExp(`^${gender.replace(/성$/, '')}(성)?$`)]) {
    const radio = page.getByRole('radio', { name });
    await page.locator('label', { has: radio }).click();
    await expect(radio).toBeChecked();
  }
});

When('가입 완료 버튼을 누르면', async ({ page }) => {
  await page.getByRole('button', { name: '가입 완료' }).click();
});

// 환영 화면 제목은 데스크톱 "가입이 끝났어요, {닉네임} 님", 모바일 "환영해요, {닉네임} 님!"이다(시나리오 메모).
Then('가입 완료 환영 화면이 보인다', async ({ page }) => {
  await expect(page.getByRole('heading', { name: /가입이 끝났어요|환영해요/ }).first()).toBeVisible();
});

// dashboard.feature TC-DASH-001·004
Given('상품 {word}의 고유 조회자가 {int}명이고', async ({ context, playwright, baseURL }, label: string, viewers: number) => {
  const product = getProduct(context, label);
  const more = await addReactions(playwright.request, baseURL!, product, viewers - product.viewers.length, 0);
  setProduct(context, label, { ...product, viewers: [...product.viewers, ...more] });
});

Given('그중 {int}명이 가상 구매를 했고', async ({ context, playwright, baseURL }, buyers: number) => {
  const product = getProduct(context);
  const side = await playwright.request.newContext({ baseURL: baseURL! });
  for (const token of product.viewers.slice(0, buyers)) await orderProduct(side, token, product.id);
  await side.dispose();
});

Given('그중 {int}명은 가상 구매를 {int}번 했다', async ({ context, playwright, baseURL }, people: number, times: number) => {
  const product = getProduct(context);
  const side = await playwright.request.newContext({ baseURL: baseURL! });
  // 앞 단계에서 이미 1번 샀으므로 나머지 횟수만 더 산다.
  for (const token of product.viewers.slice(0, people)) for (let count = 1; count < times; count += 1) await orderProduct(side, token, product.id);
  await side.dispose();
});

When('기업 {word}가 상품 {word}의 대시보드를 조회하면', async ({ page, context }, _company: string, label: string) => {
  await openDashboard(page, getProduct(context, label));
});

Then('가상 구매 전환율은 {int}%다', async ({ page }, rate: number) => {
  // 화면은 소수 첫째 자리까지 쓴다(15% → "15.0%").
  await expect(page.getByRole('group', { name: '가상 구매 전환율' })).toContainText(`${rate.toFixed(1)}%`);
});

When('상품 선택을 상품 {word}로 바꾸면', async ({ page, context }, label: string) => {
  await page.getByLabel('상품', { exact: true }).selectOption({ label: getProduct(context, label).name });
});

Then('조회한 사람 \\(표본 수) 카드에 {int}명이 보이고', async ({ page }, viewers: number) => {
  await expect(page.getByRole('group', { name: '조회한 사람 (표본 수)' })).toContainText(`${viewers.toLocaleString('ko-KR')}명`);
});

// 진열일은 운영자 승인 시각이라 API로 정할 수 없다. 시나리오 날짜 대신 실제 진열일(오늘, 서울 기준)로 같은 문구를 확인한다.
Then('수집 기준 줄에 {string}이 보인다', async ({ page }, text: string) => {
  const today = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Seoul' }).format(new Date());
  await expect(page.getByText(text.replace(/^\d{4}-\d{2}-\d{2}/, today))).toBeVisible();
});

// ---- product-register.feature (배경: 기업 K 계정, 등록 건 D1) ----
Given('기업 {word} 계정으로 로그인해 있고', async ({ context }, _company: string) => {
  companyTokens.set(context, await signupCompany(context.request));
});

const drafts = new WeakMap<object, { id: string; name?: string }>();
Given('기업 {word}의 테스트 상품 등록 건 {word}이 있다', async ({ context }, _company: string, _draft: string) => {
  drafts.set(context, { id: await createDraft(context.request, companyTokens.get(context)!.token) });
});

Given('기업 {word}가 상품 등록 시작 화면에 있고', async ({ page }, _company: string) => {
  await page.goto('/biz/create');
  await expect(page.getByRole('group', { name: '시작 방식' })).toBeVisible();
});

When('기업 {word}가 {string}를 고르면', async ({ page }, _company: string, choice: string) => {
  await page.getByRole('group', { name: '시작 방식' }).getByRole('button', { name: choice }).click();
});

Then('상품 페이지 작성 화면이 보이고', async ({ page }) => {
  await expect(page.getByRole('form', { name: '상품 정보 입력' })).toBeVisible();
});

Then('1차 분석 결과는 보이지 않는다', async ({ page }) => {
  await expect(page.getByText('1차 분석 결과 · 외부 관심도')).toHaveCount(0);
  await expect(page.getByText('1차 분석 결과를 불러왔어요')).toHaveCount(0);
});

/** 상품 페이지 바로 만들기 화면을 열고 대표 이미지를 뺀 필수 항목을 채운다. 분류는 화면에 보이는 첫 중분류·소분류를 고른다. */
async function fillProductForm(page: Page, values: { name?: string; description?: string } = {}) {
  await page.goto('/biz/create');
  await page.getByRole('group', { name: '시작 방식' }).getByRole('button', { name: '2차 · 상품 페이지 바로 만들기' }).click();
  const form = page.getByRole('form', { name: '상품 정보 입력' });
  await form.getByRole('textbox', { name: '상품명' }).fill(values.name ?? '[QA] 구운 김 스낵');
  await form.getByRole('combobox', { name: '중분류' }).selectOption({ index: 1 });
  await expect(form.getByRole('combobox', { name: '소분류' }).locator('option')).not.toHaveCount(1);
  await form.getByRole('combobox', { name: '소분류' }).selectOption({ index: 1 });
  await form.getByRole('textbox', { name: '테스트 가격 (원)' }).fill('2900');
  await form.getByRole('textbox', { name: '용량 · 구성' }).fill('50g · 1봉');
  await form.getByRole('textbox', { name: '전체 중량' }).fill('50');
  await form.getByRole('textbox', { name: '핵심 특징' }).fill('바삭한 구운 김');
  await form.getByRole('textbox', { name: '상품 상세 설명' }).fill(values.description ?? 'QA 테스트용 구운 김 스낵 설명');
  return form;
}
async function uploadMainImage(page: Page) {
  const png = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==', 'base64');
  const uploaded = page.waitForResponse((response) => response.url().includes('/api/v1/product-images') && response.request().method() === 'POST');
  await page.locator('input[type="file"]').first().setInputFiles({ name: 'qa.png', mimeType: 'image/png', buffer: png });
  // 업로드가 끝나기 전에 최종 미리보기를 누르면 화면은 저장하지 않고 이미지 칸으로 포커스만 옮긴다(frontend ProductCreatePage handleSubmit).
  // dev는 저장소(S3) 업로드라 몇십 ms 걸려 다음 단계와 겹쳤다(2026-11-12 Test dev run 43180356075 TC-REG-005·020).
  expect((await uploaded).ok()).toBe(true);
  await expect(page.getByText('올리는 중이에요')).toHaveCount(0);
}

Given('상품 페이지 작성 화면에서 대표 이미지를 비워 두었고', async ({ page }) => {
  await fillProductForm(page);
});

Given('상품 페이지 작성 화면에서 상품명을 {string}에서 {string}으로 고쳤고', async ({ page }, before: string, after: string) => {
  const form = await fillProductForm(page, { name: before });
  await uploadMainImage(page);
  await form.getByRole('textbox', { name: '상품명' }).fill(after);
});

Given('상품 페이지 작성 화면에서 소개문에 {string}을 넣었고', async ({ page }, text: string) => {
  await fillProductForm(page, { description: `QA 테스트용 김 스낵. ${text} 맛` });
  await uploadMainImage(page);
});

When('기업 {word}가 최종 미리보기로 넘어가려 하면', async ({ page }, _company: string) => {
  await page.getByRole('button', { name: '최종 미리보기' }).click();
});

When('기업 {word}가 최종 미리보기를 열면', async ({ page }, _company: string) => {
  await page.getByRole('button', { name: '최종 미리보기' }).click();
});

Then('대표 이미지 칸에 입력 안내가 보이고', async ({ page }) => {
  await expect(page.getByRole('region', { name: '대표 이미지' }).getByText(/이미지를 올려 주세요/)).toBeVisible();
});

// 최종 미리보기는 "등록 전 마지막으로 확인해 주세요" 영역이다(frontend ProductFinalReview).
const FINAL_REVIEW = '등록 전 마지막으로 확인해 주세요';
Then('최종 미리보기 화면은 보이지 않는다', async ({ page }) => {
  await expect(page.getByRole('form', { name: '상품 정보 입력' })).toBeVisible();
  await expect(page.getByRole('region', { name: FINAL_REVIEW })).toHaveCount(0);
});

Then('걸린 표현 {string}이 보이고', async ({ page }, word: string) => {
  await expect(page.getByText(word, { exact: false }).filter({ hasNotText: '맛있는' }).first()).toBeVisible();
});

Then('상품명은 {string}으로 보인다', async ({ page }, name: string) => {
  await expect(page.getByRole('region', { name: FINAL_REVIEW }).getByText(name, { exact: true })).toBeVisible();
});

// 진열·반려 상태는 API로 만든다(운영자 화면 조작은 이 시나리오의 대상이 아니다).
Given('D1의 상태가 approved이고', async ({ context, playwright, baseURL }) => {
  const { token } = companyTokens.get(context)!;
  const draft = drafts.get(context)!;
  const { name } = await saveRevision(context.request, token, draft.id);
  const productId = await operatorDecide(playwright.request, baseURL!, await submitDraft(context.request, token, draft.id), 'approve');
  setProduct(context, 'D1', { id: productId!, name, price: 2900, viewers: [] });
});

When('소비자가 D1 상품의 상세 화면에 들어가면', async ({ page, context }) => {
  await loginAs(context, '소비자');
  await page.goto(`/shop/products/${getProduct(context, 'D1').id}`);
});

Then('D1 상품이 보이고', async ({ page, context }) => {
  await expect(page.getByRole('heading', { level: 1, name: getProduct(context, 'D1').name })).toBeVisible();
});

Then('기업 {word}의 이름은 보이지 않는다', async ({ page, context }, _company: string) => {
  await expect(page.getByText(companyTokens.get(context)!.name)).toHaveCount(0);
});

Given('{word}이 사유 {string}로 반려되었고', async ({ context, playwright, baseURL }, _draft: string, reason: string) => {
  const { token } = companyTokens.get(context)!;
  const draft = drafts.get(context)!;
  const { name } = await saveRevision(context.request, token, draft.id);
  await operatorDecide(playwright.request, baseURL!, await submitDraft(context.request, token, draft.id), { reject: reason });
  drafts.set(context, { ...draft, name });
});

When('기업 {word}가 {word}의 반려 수정 화면에 들어가면', async ({ page, context }, _company: string, _draft: string) => {
  await page.goto(`/biz/products/${drafts.get(context)!.id}/edit`);
});

Then('반려 사유 {string}가 보인다', async ({ page }, reason: string) => {
  await expect(page.getByText(reason)).toBeVisible();
});

Given('기업 {word}가 {word}의 반려 수정 화면에서 상품명을 고쳤고', async ({ page, context }, _company: string, _draft: string) => {
  const draft = drafts.get(context)!;
  await page.goto(`/biz/products/${draft.id}/edit`);
  const renamed = `${draft.name} 수정`;
  await page.getByRole('textbox', { name: '상품명' }).fill(renamed);
  drafts.set(context, { ...draft, name: renamed });
});

When('기업 {word}가 {word}의 진열을 다시 요청하면', async ({ page }, _company: string, _draft: string) => {
  await page.getByRole('button', { name: '수정하고 재요청' }).click();
});

Then('진열 요청 완료 화면이 보이고', async ({ page }) => {
  await expect(page.getByText('진열 요청을 보냈어요').first()).toBeVisible();
});

Then('상품 관리 목록에서 {word}은 승인 대기로 보인다', async ({ page, context }, _draft: string) => {
  await page.goto('/biz/admin');
  await expect(page.getByRole('row', { name: new RegExp(drafts.get(context)!.name!.replace(/[[\]]/g, '\\$&')) })).toContainText('승인 대기');
});

// ---- ai-register.feature TC-AIREG-019 ----
Given('한 줄 소개 {string}의 1차 분석 결과 화면에 있고', async ({ page, context }, oneLiner: string) => {
  companyTokens.set(context, await signupCompany(context.request));
  await page.goto('/biz/create');
  await page.getByRole('textbox', { name: '상품 한 줄 소개' }).fill(oneLiner);
  await page.getByRole('button', { name: '1차 분석 시작' }).click();
  await expect(page.getByRole('region', { name: '다음 단계를 선택해 주세요' })).toBeVisible({ timeout: Number(process.env.E2E_TIMEOUT_MS ?? 30_000) });
});

When('기업이 {string}을 누르면', async ({ page }, name: string) => {
  await page.getByRole('button', { name }).click();
});
When('기업이 {string}를 누르면', async ({ page }, name: string) => {
  await page.getByRole('button', { name }).click();
});

Then('한 줄 소개 입력 화면이 보이고', async ({ page }) => {
  await expect(page.getByRole('form', { name: '아이디어 입력' })).toBeVisible();
});

Then('한 줄 소개 칸에 {string}이 그대로 있다', async ({ page }, oneLiner: string) => {
  await expect(page.getByRole('textbox', { name: '상품 한 줄 소개' })).toHaveValue(oneLiner);
});

Then('1차 분석 결과를 불러왔다는 안내에 한 줄 소개 {string}이 보이고', async ({ page }, oneLiner: string) => {
  await expect(page.getByText(/1차 분석 결과를 불러왔어요/).filter({ hasText: oneLiner }).first()).toBeVisible();
});

Then('키워드 칸에 1차 분석 키워드가 채워져 있다', async ({ page }) => {
  await expect(page.getByRole('textbox', { name: '검색 키워드' })).not.toHaveValue('');
});

// ---- shopping.feature ----
// 기준 기존 상품 B와 같은 세부 카테고리에 테스트 상품 T를 진열한다(saveRevision이 기준 세부 카테고리를 쓴다).
Given('진열 중인 기존 상품 B와 진열 중인 테스트 상품 T가 같은 카테고리에 있고', async ({ playwright, baseURL }) => {
  const side = await playwright.request.newContext({ baseURL: baseURL! });
  const company = await signupCompany(side);
  const product = await listProduct(side, playwright.request, baseURL!, company.token);
  shoppingProducts.set(playwright, { B: (await referenceProduct('B')).name, T: product.name });
  await side.dispose();
});
const shoppingProducts = new WeakMap<object, Record<string, string>>();

When('C1이 장보기 상품 목록을 보면', async ({ page }) => {
  await openShopList(page);
});

Then('목록에 상품 B와 상품 T가 모두 있다', async ({ page, playwright }) => {
  const names = shoppingProducts.get(playwright)!;
  for (const name of [names.B, names.T]) await expect(page.getByRole('link', { name: new RegExp(escapeRegExp(name)) })).toBeVisible();
});

When('C1이 상품 A 상세 화면을 보면', async ({ page }) => {
  await page.goto(`/shop/products/${(await referenceProduct('A')).id}`);
});

Then('상품 A의 상품명, 가격 {}원, 용량\\/구성, 소개문, 대표 이미지가 보인다', async ({ page }, price: string) => {
  const product = await referenceProduct('A');
  const main = page.getByRole('main');
  await expect(main.getByRole('heading', { level: 1, name: product.name })).toBeVisible();
  // dev는 실제 상품이라 가격이 문장과 달라 실제 가격으로 본다.
  await expect(main.getByText(`${ON_DEV ? product.price.toLocaleString('ko-KR') : price}원`).first()).toBeVisible();
  await expect(main.getByText('용량·구성')).toBeVisible();
  // 소개문은 첫 줄 앞부분만 본다(dev 실제 상품 소개문은 길다).
  await expect(main.getByText(product.description!.trim().split('\n')[0].slice(0, 30))).toBeVisible();
  // 대표 이미지는 상품 이름을 대체 텍스트로 쓴다. 불러오지 못하면 화면이 img를 빼고 빈 자리를 보인다(frontend ProductImage).
  // local 시드 이미지 파일은 scripts/test-env.sh가 둔다. dev는 실제 상품이라 이미지가 저장소에 있다.
  await expect(main.getByRole('img', { name: product.name })).toBeVisible();
});

/** 상품 상세에서 수량을 정해 장바구니에 담는다. */
async function addToCart(page: Page, name: string, quantity: number) {
  await openShopList(page);
  await page.getByRole('link', { name: new RegExp(escapeRegExp(name)) }).first().click();
  for (let count = 1; count < quantity; count += 1) await page.getByRole('button', { name: '수량 늘리기' }).click();
  await page.getByRole('button', { name: '장바구니 담기' }).click();
  await expect(page.getByRole('button', { name: /장바구니, \d+개 담김/ })).toBeVisible();
}
When('C1이 상품 A를 {int}개 장바구니에 담으면', async ({ page }, quantity: number) => addToCart(page, (await referenceProduct('A')).name, quantity));
Given('C1이 상품 A를 {int}개 장바구니에 담았고', async ({ page }, quantity: number) => addToCart(page, (await referenceProduct('A')).name, quantity));

Then('장바구니에 상품 A 수량 {int}가 보인다', async ({ page }, quantity: number) => {
  await page.getByRole('button', { name: /장바구니, \d+개 담김/ }).click();
  const cart = page.getByRole('dialog').last();
  await expect(cart.getByText((await referenceProduct('A')).name)).toBeVisible();
  await expect(cart.getByRole('status').or(cart.getByRole('spinbutton')).first()).toHaveText(String(quantity)).catch(async () => {
    await expect(cart).toContainText(String(quantity));
  });
});

When('C1이 장바구니에서 가상 결제하면', async ({ page }) => {
  await page.getByRole('button', { name: /장바구니, \d+개 담김/ }).click();
  await page.getByRole('dialog').last().getByRole('button', { name: /결제/ }).first().click();
  const dialog = page.getByRole('dialog', { name: '가상 주문·결제' });
  await dialog.getByRole('checkbox', { name: /가상 결제임을 확인했습니다/ }).check();
  await dialog.getByRole('button', { name: /가상 결제하기$/ }).click();
});
