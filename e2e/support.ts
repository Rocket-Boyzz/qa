// E2E 공용 함수. api-tests/support.py의 흐름을 옮긴 것이다. 서명 키·운영자 비밀번호는 테스트 환경 전용 더미 기본값(docs/test-env.md).
// dev 서버 대상(test-dev.yml)에서는 워크플로가 qa Environment dev의 값으로 넣는다.
import { createHmac, randomUUID } from 'node:crypto';
import { request as apiRequest, type APIRequestContext, type BrowserContext } from '@playwright/test';

const JWT_SECRET = process.env.JWT_SECRET ?? 'qa-test-only-jwt-secret-0123456789abcdef';
const OPERATOR_PASSWORD = process.env.OPERATOR_PASSWORD ?? 'qa-test-only-operator-pw';
const OPERATOR_LOGIN_ID = process.env.OPERATOR_LOGIN_ID ?? 'qa_operator'; // test-data/seed.sql
/** 테스트가 만든 기업·상품 이름 앞에 붙인다. dev에서 사람이 만든 데이터와 구분한다(api-tests/support.py NAME_PREFIX와 같다). */
const NAME_PREFIX = '[QA]';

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
export async function signupConsumer(request: APIRequestContext): Promise<string> {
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

export type ReferenceProduct = { id: string; name: string; price: number; description?: string; imageUrl: string };
let reference: Promise<{ A: ReferenceProduct; B: ReferenceProduct; categoryId: number }> | undefined;

/**
 * 문장의 "진열 중인 (기존) 상품 A·B"로 쓸 실제 진열 상품 두 개와 그 세부 카테고리. api-tests/support.py reference_products와 같은 규칙이다.
 * local은 시드(test-data/seed.sql, QA 샘플 상품 A 3,000원·B 4,500원)가 뽑히고, dev는 QA 시드가 없어 실제 등록 상품에서 고른다.
 * 대표 이미지가 있는 기존 상품이 두 개 이상인 세부 카테고리 중 번호가 가장 작은 것, 그 안에서 이름순으로 A·B. 테스트가 만드는 상품도 이 카테고리에 넣는다.
 * 목록 조회에는 소비자 로그인이 필요해 브라우저와 따로인 요청 컨텍스트에서 소비자를 가입시킨다(브라우저 로그인 쿠키를 건드리지 않는다).
 */
export function referenceProducts() {
  reference ??= (async () => {
    const request = await apiRequest.newContext({ baseURL: process.env.FRONTEND_URL ?? 'http://localhost:3000' });
    try {
      const auth = bearer(await signupConsumer(request));
      const byCategory = new Map<number, ReferenceProduct[]>();
      let cursor: string | null = null;
      do {
        const response = await request.get('/api/v1/products', { params: { size: 100, ...(cursor ? { cursor } : {}) }, headers: auth });
        await expectOk(response);
        const page: { items: (ReferenceProduct & { productType: string; categoryId: number })[]; nextCursor: string | null } = await response.json();
        for (const item of page.items) {
          if (item.productType === 'existing' && item.imageUrl) byCategory.set(item.categoryId, [...(byCategory.get(item.categoryId) ?? []), item]);
        }
        cursor = page.nextCursor;
      } while (cursor);
      const categoriesResponse = await request.get('/api/v1/categories', { headers: auth });
      await expectOk(categoriesResponse);
      const categories = new Map<number, { depth: number }>(
        (await categoriesResponse.json()).items.map((c: { id: number }) => [c.id, c]),
      );
      const categoryId = [...byCategory.keys()].filter((id) => byCategory.get(id)!.length >= 2 && categories.get(id)?.depth === 3).sort((x, y) => x - y)[0];
      if (categoryId === undefined) throw new Error('대표 이미지가 있는 진열 중 기존 상품이 같은 세부 카테고리에 두 개 이상 없다(local은 test-data/seed.sql 확인).');
      const [a, b] = byCategory.get(categoryId)!.sort((x, y) => (x.name < y.name ? -1 : x.name > y.name ? 1 : 0));
      const detail = await request.get(`/api/v1/products/${a.id}`, { headers: auth });
      await expectOk(detail);
      return { A: await detail.json(), B: b, categoryId };
    } finally {
      await request.dispose();
    }
  })();
  return reference;
}

/** dev 서버 대상(test-dev.yml). 기준 상품이 실제 상품이라 문장의 가격·소개문과 달라, 그 값은 문장 대신 실제 값으로 확인한다. */
export const ON_DEV = process.env.TEST_TARGET === 'dev';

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

/** 새 기업을 가입·로그인시키고 accessToken과 이름을 돌려준다. request가 브라우저 컨텍스트의 것이면 로그인 쿠키가 그 브라우저에 남는다. */
export async function signupCompany(request: APIRequestContext): Promise<{ token: string; name: string }> {
  const password = randomUUID().replaceAll('-', '');
  const loginId = `qa_${randomUUID().slice(0, 8)}`;
  // 이름에 무작위 꼬리를 붙여 "기업 이름이 보이지 않는다"(TC-REG-008)를 다른 기업 이름과 섞이지 않게 확인한다.
  const name = `${NAME_PREFIX} 테스트 기업 ${randomUUID().slice(0, 4)}`;
  await expectOk(await request.post('/api/v1/companies', { data: { name, bizRegNo: fakeBizRegNo(), loginId, password, passwordConfirm: password } }));
  const login = await request.post('/api/v1/companies/login', { data: { loginId, password } });
  await expectOk(login);
  return { token: (await login.json()).accessToken, name };
}

const bearer = (token: string) => ({ Authorization: `Bearer ${token}` });

/** 등록 건(직접 작성 경로)을 만든다. 수정본은 아직 없다. */
export async function createDraft(request: APIRequestContext, token: string): Promise<string> {
  const draft = await request.post('/api/v1/product-drafts', { data: { entryPath: 'direct' }, headers: bearer(token) });
  await expectOk(draft);
  return (await draft.json()).id;
}

/** 등록 건에 대표 이미지를 올리고 필수 항목을 채운 수정본을 저장한다. {name, price}를 돌려준다. */
export async function saveRevision(request: APIRequestContext, token: string, draftId: string, overrides: Record<string, unknown> = {}): Promise<{ name: string; price: number }> {
  const image = await request.post('/api/v1/product-images', { multipart: { file: { name: 'qa.png', mimeType: 'image/png', buffer: TINY_PNG } }, headers: bearer(token) });
  await expectOk(image);
  const revision = {
    name: `${NAME_PREFIX} 등록 상품 ${randomUUID().slice(0, 8)}`, categoryId: (await referenceProducts()).categoryId, price: 2900, totalAmount: 500, unitLabel: '500g',
    keyFeatures: '산지에서 바로 보내는 사과', description: 'QA 테스트용 사과 상품 설명', keywords: ['사과'],
    mainProductImageId: (await image.json()).id, ...overrides,
  };
  await expectOk(await request.post(`/api/v1/product-drafts/${draftId}/revisions`, { data: revision, headers: bearer(token) }));
  return { name: String(revision.name), price: Number(revision.price) };
}

/** 진열을 요청하고 심사 ID를 돌려준다. */
export async function submitDraft(request: APIRequestContext, token: string, draftId: string): Promise<string> {
  const submit = await request.post(`/api/v1/product-drafts/${draftId}/submit`, { headers: { ...bearer(token), 'Idempotency-Key': `qa-submit-${randomUUID()}` } });
  await expectOk(submit);
  return (await submit.json()).productReviewId;
}

/** 운영자가 심사를 승인(상품 ID를 돌려줌)하거나 사유와 함께 반려한다. 운영자 호출은 별도 요청 컨텍스트로 해 브라우저의 로그인 쿠키를 덮어쓰지 않는다. */
export async function operatorDecide(playwrightRequest: RequestFactory, baseURL: string, reviewId: string, decision: { reject: string } | 'approve'): Promise<string | null> {
  const side = await playwrightRequest.newContext({ baseURL });
  try {
    const operator = await side.post('/api/v1/operators/login', { data: { loginId: OPERATOR_LOGIN_ID, password: OPERATOR_PASSWORD } });
    await expectOk(operator);
    const auth = bearer((await operator.json()).accessToken);
    if (decision === 'approve') {
      const approve = await side.post(`/api/v1/operator/product-reviews/${reviewId}/approve`, { headers: auth });
      await expectOk(approve);
      return (await approve.json()).productId;
    }
    await expectOk(await side.post(`/api/v1/operator/product-reviews/${reviewId}/reject`, { data: { reason: decision.reject }, headers: auth }));
    return null;
  } finally {
    await side.dispose();
  }
}

/** 기업(token)의 상품 하나를 등록·진열 요청·승인까지 마쳐 진열한다. 진열한 상품은 워커 끝에 내린다(listedProducts). */
export async function listProduct(request: APIRequestContext, playwrightRequest: RequestFactory, baseURL: string, token: string, overrides: Record<string, unknown> = {}): Promise<{ id: string; name: string; price: number; draftId: string }> {
  const draftId = await createDraft(request, token);
  const { name, price } = await saveRevision(request, token, draftId, overrides);
  const id = (await operatorDecide(playwrightRequest, baseURL, await submitDraft(request, token, draftId), 'approve'))!;
  listedProducts.push({ token, id });
  return { id, name, price, draftId };
}

/**
 * 브라우저 컨텍스트를 새 기업으로 로그인시키고, 그 기업의 상품 하나를 등록·진열 요청·운영자 승인까지 마쳐 진열한다.
 * 흐름은 api-tests/support.py list_new_product와 같다. 기업 토큰은 companyTokens에 남겨 같은 기업의 상품을 더 진열할 수 있게 한다.
 */
export async function loginCompanyWithListedProduct(context: BrowserContext, playwrightRequest: RequestFactory, baseURL: string): Promise<{ id: string; name: string; price: number }> {
  const company = await signupCompany(context.request);
  companyTokens.set(context, company);
  return listProduct(context.request, playwrightRequest, baseURL, company.token);
}

/** 브라우저 컨텍스트에 로그인한 기업(토큰·이름). */
export const companyTokens = new WeakMap<BrowserContext, { token: string; name: string }>();

/** 소비자 n명을 가입시키고 accessToken 목록을 돌려준다(연령대·성별만 가진 가짜 계정). */
export async function signupConsumers(request: APIRequestContext, count: number): Promise<string[]> {
  const tokens: string[] = [];
  for (let index = 0; index < count; index += 1) tokens.push(await signupConsumer(request));
  return tokens;
}

/** 소비자(token)가 상품 상세를 한 번 본다(product_view 이벤트). */
export async function viewProduct(request: APIRequestContext, token: string, product: { id: string; price: number }): Promise<void> {
  const event = { id: randomUUID(), eventType: 'product_view', productId: product.id, presentedPrice: product.price, occurredAt: new Date().toISOString() };
  await expectOk(await request.post('/api/v1/events', { data: { events: [event] }, headers: bearer(token) }));
}

/** 소비자(token)가 상품을 quantity개 바로 구매(가상 주문)한다. 구매 이벤트는 주문 API가 만든다. */
export async function orderProduct(request: APIRequestContext, token: string, productId: string, quantity = 1): Promise<void> {
  const order = { purchasePath: 'direct', items: [{ productId, quantity }], payLabel: '가상 카드' };
  await expectOk(await request.post('/api/v1/virtual-orders', { data: order, headers: { ...bearer(token), 'Idempotency-Key': `qa-order-${randomUUID()}` } }));
}

/**
 * 진열 상품에 소비자 viewers명의 상세 조회를 넣고, 그중 buyers명은 1개씩 바로 구매(가상 주문)한다.
 * 고유 조회자 = viewers, 고유 가상 구매자 = buyers가 된다. 구매 이벤트는 주문 API가 만든다(api-tests place_order와 같다).
 * 소비자는 연령대·성별만 가진 가짜 계정이다.
 */
export async function addReactions(playwrightRequest: RequestFactory, baseURL: string, product: { id: string; price: number }, viewers: number, buyers: number): Promise<string[]> {
  const side = await playwrightRequest.newContext({ baseURL });
  try {
    const tokens = await signupConsumers(side, viewers);
    for (const [index, token] of tokens.entries()) {
      await viewProduct(side, token, product);
      if (index < buyers) await orderProduct(side, token, product.id);
    }
    return tokens;
  } finally {
    await side.dispose();
  }
}
