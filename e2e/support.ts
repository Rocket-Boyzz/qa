// E2E 공용 함수. api-tests/support.py의 흐름을 옮긴 것이다. 서명 키·운영자 비밀번호는 테스트 환경 전용 더미 기본값(docs/test-env.md).
// dev 서버 대상(test-dev.yml)에서는 워크플로가 qa Environment dev의 값으로 넣는다.
import { createHmac, randomUUID } from 'node:crypto';
import type { APIRequestContext, BrowserContext } from '@playwright/test';

const JWT_SECRET = process.env.JWT_SECRET ?? 'qa-test-only-jwt-secret-0123456789abcdef';
const OPERATOR_PASSWORD = process.env.OPERATOR_PASSWORD ?? 'qa-test-only-operator-pw';
const OPERATOR_LOGIN_ID = process.env.OPERATOR_LOGIN_ID ?? 'qa_operator'; // test-data/seed.sql
/** 테스트가 만든 기업·상품 이름 앞에 붙인다. dev에서 사람이 만든 데이터와 구분한다(api-tests/support.py NAME_PREFIX와 같다). */
const NAME_PREFIX = '[QA]';
const SEED_LEAF_CATEGORY_ID = 9003; // test-data/seed.sql의 세부 카테고리(수정본은 세부 카테고리만 받는다)

export type Role = '소비자' | '기업' | '운영자';

const base64url = (value: string | Buffer) => Buffer.from(value).toString('base64url');

/** backend와 같은 JWT_SECRET으로 가입용 토큰(HS256)을 직접 서명한다. 클레임은 api-tests/support.py의 sign_signup_token과 같다. */
export function signSignupToken(ttlSeconds = 600): string {
  const now = Math.floor(Date.now() / 1000);
  const header = { alg: 'HS256', typ: 'JWT' };
  const claims = { iat: now, exp: now + ttlSeconds, typ: 'signup', provider: 'kakao', providerUid: `qa-${randomUUID()}` };
  const signingInput = [header, claims].map((part) => base64url(JSON.stringify(part))).join('.');
  const signature = createHmac('sha256', JWT_SECRET).update(signingInput).digest();
  return `${signingInput}.${base64url(signature)}`;
}

async function expectOk(response: Awaited<ReturnType<APIRequestContext['post']>>) {
  if (!response.ok()) throw new Error(`${response.url()} → ${response.status()} ${await response.text()}`);
}

/** 가짜 사업자등록번호(숫자 10자리). backend가 마지막 자리 검증 숫자를 확인하므로(ROC-108) 앞 9자리로 계산해 붙인다. 실제 번호가 아니다. */
function fakeBizRegNo(): string {
  const digits = Array.from({ length: 9 }, () => Math.floor(Math.random() * 10));
  const weights = [1, 3, 7, 1, 3, 7, 1, 3, 5];
  const total = digits.reduce((sum, digit, i) => sum + digit * weights[i], 0) + Math.floor((digits[8] * 5) / 10);
  return digits.join('') + String((10 - (total % 10)) % 10);
}

/** 소비자를 가입 API로 만들고 accessToken을 돌려준다. 응답의 refreshToken 쿠키는 request가 속한 컨텍스트에 남는다. */
async function signupConsumer(request: APIRequestContext): Promise<string> {
  // 연령대·성별만 가진 계정. 개인정보는 쓰지 않는다.
  const body = { nickname: `qa-${randomUUID().slice(0, 8)}`, ageGroup: '20대', gender: '여' };
  const response = await request.put('/api/v1/consumers/me/profile', { data: body, headers: { Authorization: `Bearer ${signSignupToken()}` } });
  await expectOk(response);
  return (await response.json()).accessToken;
}

/**
 * 역할별 계정을 API로 만들어 로그인 상태로 만든다. UI로 로그인하지 않는다.
 * 응답의 refreshToken 쿠키가 브라우저 컨텍스트에 남고, 앱은 시작할 때 그 쿠키로 로그인 상태를 되살린다(frontend restoreSession).
 * 호출은 frontend 주소(baseURL)로 보낸다: nginx가 /api를 backend로 넘기고, 쿠키 Path(/api/v1/auth)가 같은 출처에서 그대로 쓰인다.
 */
export async function loginAs(context: BrowserContext, role: Role): Promise<void> {
  const request = context.request;
  if (role === '소비자') {
    await signupConsumer(request);
  } else if (role === '기업') {
    const password = randomUUID().replaceAll('-', '');
    const loginId = `qa_${randomUUID().slice(0, 8)}`;
    const signup = { name: `${NAME_PREFIX} 테스트 기업`, bizRegNo: fakeBizRegNo(), loginId, password, passwordConfirm: password };
    await expectOk(await request.post('/api/v1/companies', { data: signup }));
    await expectOk(await request.post('/api/v1/companies/login', { data: { loginId, password } }));
  } else {
    await expectOk(await request.post('/api/v1/operators/login', { data: { loginId: OPERATOR_LOGIN_ID, password: OPERATOR_PASSWORD } }));
  }
}

/** 진열 중 상품의 이름 → 가격. 화면과 같은 목록 API를 쓴다(조회에는 로그인이 필요해 별도 컨텍스트에서 소비자를 가입시킨다). */
export async function listedProductPrices(playwrightRequest: { newContext(options: { baseURL: string }): Promise<APIRequestContext> }, baseURL: string): Promise<Record<string, number>> {
  const request = await playwrightRequest.newContext({ baseURL });
  try {
    const token = await signupConsumer(request);
    // 시드 세부 카테고리로 좁힌다. dev는 진열 상품이 많아 첫 페이지에 시드 상품이 없을 수 있다.
    const response = await request.get(`/api/v1/products?size=100&categoryId=${SEED_LEAF_CATEGORY_ID}`, { headers: { Authorization: `Bearer ${token}` } });
    await expectOk(response);
    return Object.fromEntries((await response.json()).items.map((item: { name: string; price: number }) => [item.name, item.price]));
  } finally {
    await request.dispose();
  }
}

// 1×1 PNG. api-tests/support.py TINY_PNG와 같다. 대표 이미지 업로드용.
const TINY_PNG = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==', 'base64');

type RequestFactory = { newContext(options: { baseURL: string }): Promise<APIRequestContext> };

/** 테스트가 진열한 상품(기업 토큰, 상품 ID). 워커가 끝날 때 fixtures.ts가 내린다. dev 장보기에 테스트 상품이 남지 않게 한다. */
export const listedProducts: { token: string; id: string }[] = [];

/** listedProducts를 모두 내린다(PATCH /company/products/{id}, ROC-131). 이미 내린 상품은 그대로 200이다. 내리지 못한 상품 ID를 돌려준다. */
export async function hideListedProducts(request: APIRequestContext): Promise<string[]> {
  const failed: string[] = [];
  for (const { token, id } of listedProducts.splice(0)) {
    const response = await request.patch(`/api/v1/company/products/${id}`, { data: { status: 'hidden' }, headers: { Authorization: `Bearer ${token}` } });
    if (!response.ok()) failed.push(`${id} (${response.status()})`);
  }
  return failed;
}

/**
 * 브라우저 컨텍스트를 새 기업으로 로그인시키고, 그 기업의 상품 하나를 등록·진열 요청·운영자 승인까지 마쳐 진열한다.
 * 흐름은 api-tests/support.py list_new_product와 같다. 운영자 호출은 별도 요청 컨텍스트로 해 브라우저의 기업 로그인 쿠키를 덮어쓰지 않는다.
 */
export async function loginCompanyWithListedProduct(context: BrowserContext, playwrightRequest: RequestFactory, baseURL: string): Promise<{ id: string; name: string; price: number }> {
  const request = context.request;
  const password = randomUUID().replaceAll('-', '');
  const loginId = `qa_${randomUUID().slice(0, 8)}`;
  await expectOk(await request.post('/api/v1/companies', { data: { name: `${NAME_PREFIX} 테스트 기업`, bizRegNo: fakeBizRegNo(), loginId, password, passwordConfirm: password } }));
  const login = await request.post('/api/v1/companies/login', { data: { loginId, password } });
  await expectOk(login);
  const auth = { Authorization: `Bearer ${(await login.json()).accessToken}` };

  const draft = await request.post('/api/v1/product-drafts', { data: { entryPath: 'direct' }, headers: auth });
  await expectOk(draft);
  const draftId = (await draft.json()).id;
  const image = await request.post('/api/v1/product-images', { multipart: { file: { name: 'qa.png', mimeType: 'image/png', buffer: TINY_PNG } }, headers: auth });
  await expectOk(image);
  const name = `${NAME_PREFIX} 등록 상품 ${randomUUID().slice(0, 8)}`;
  const revision = {
    name, categoryId: SEED_LEAF_CATEGORY_ID, price: 2900, totalAmount: 500, unitLabel: '500g',
    keyFeatures: '산지에서 바로 보내는 사과', description: 'QA 테스트용 사과 상품 설명', keywords: ['사과'],
    mainProductImageId: (await image.json()).id,
  };
  await expectOk(await request.post(`/api/v1/product-drafts/${draftId}/revisions`, { data: revision, headers: auth }));
  const submit = await request.post(`/api/v1/product-drafts/${draftId}/submit`, { headers: { ...auth, 'Idempotency-Key': `qa-submit-${randomUUID()}` } });
  await expectOk(submit);
  const reviewId = (await submit.json()).productReviewId;

  const side = await playwrightRequest.newContext({ baseURL });
  try {
    const operator = await side.post('/api/v1/operators/login', { data: { loginId: OPERATOR_LOGIN_ID, password: OPERATOR_PASSWORD } });
    await expectOk(operator);
    const approve = await side.post(`/api/v1/operator/product-reviews/${reviewId}/approve`, { headers: { Authorization: `Bearer ${(await operator.json()).accessToken}` } });
    await expectOk(approve);
    const productId = (await approve.json()).productId;
    listedProducts.push({ token: auth.Authorization.slice('Bearer '.length), id: productId });
    return { id: productId, name, price: revision.price };
  } finally {
    await side.dispose();
  }
}

/**
 * 진열 상품에 소비자 viewers명의 상세 조회를 넣고, 그중 buyers명은 1개씩 바로 구매(가상 주문)한다.
 * 고유 조회자 = viewers, 고유 가상 구매자 = buyers가 된다. 구매 이벤트는 주문 API가 만든다(api-tests place_order와 같다).
 * 소비자는 연령대·성별만 가진 가짜 계정이다.
 */
export async function addReactions(playwrightRequest: RequestFactory, baseURL: string, product: { id: string; price: number }, viewers: number, buyers: number): Promise<void> {
  const side = await playwrightRequest.newContext({ baseURL });
  try {
    for (let index = 0; index < viewers; index += 1) {
      const auth = { Authorization: `Bearer ${await signupConsumer(side)}` };
      const event = { id: randomUUID(), eventType: 'product_view', productId: product.id, presentedPrice: product.price, occurredAt: new Date().toISOString() };
      await expectOk(await side.post('/api/v1/events', { data: { events: [event] }, headers: auth }));
      if (index < buyers) {
        const order = { purchasePath: 'direct', items: [{ productId: product.id, quantity: 1 }], payLabel: '가상 카드' };
        await expectOk(await side.post('/api/v1/virtual-orders', { data: order, headers: { ...auth, 'Idempotency-Key': `qa-order-${randomUUID()}` } }));
      }
    }
  } finally {
    await side.dispose();
  }
}
