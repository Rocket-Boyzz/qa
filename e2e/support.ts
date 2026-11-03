// E2E 공용 함수. api-tests/support.py의 흐름을 옮긴 것이다. 서명 키·운영자 비밀번호는 테스트 환경 전용 더미 기본값(docs/test-env.md).
import { createHmac, randomUUID } from 'node:crypto';
import type { APIRequestContext, BrowserContext } from '@playwright/test';

const JWT_SECRET = process.env.JWT_SECRET ?? 'qa-test-only-jwt-secret-0123456789abcdef';
const OPERATOR_PASSWORD = process.env.OPERATOR_PASSWORD ?? 'qa-test-only-operator-pw';
const OPERATOR_LOGIN_ID = 'qa_operator'; // test-data/seed.sql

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
    const signup = { name: 'QA 테스트 기업', bizRegNo: fakeBizRegNo(), loginId, password, passwordConfirm: password };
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
    const response = await request.get('/api/v1/products?size=100', { headers: { Authorization: `Bearer ${token}` } });
    await expectOk(response);
    return Object.fromEntries((await response.json()).items.map((item: { name: string; price: number }) => [item.name, item.price]));
  } finally {
    await request.dispose();
  }
}
