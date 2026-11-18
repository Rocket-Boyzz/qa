import { appendFileSync, readdirSync, readFileSync, existsSync } from 'node:fs';
import { join, basename } from 'node:path';
import { test as base, createBdd } from 'playwright-bdd';
import { hideListedProducts } from './support';

// 개발 레포(frontend) 복사본의 .feature 위치. 로컬은 qa 옆 폴더, CI는 워크플로가 .src/frontend로 받고 이 변수를 지정한다.
const FRONTEND_FEATURES_DIR = process.env.FRONTEND_FEATURES_DIR ?? '../../frontend/src/features';

/**
 * 복사본에서 `@todo`가 붙은 시나리오 이름(`파일명 → 이름 집합`)과 복사본에 있는 시나리오 이름을 읽는다.
 * api-tests와 같은 판단: 복사본에 없거나 @todo가 있으면 아직 구현되지 않은 것으로 본다. 폴더가 없으면 null(모두 실행).
 */
export function readCopies(dir: string): Map<string, { todo: Set<string>; all: Set<string> }> | null {
  if (!existsSync(dir)) return null;
  const copies = new Map<string, { todo: Set<string>; all: Set<string> }>();
  for (const file of readdirSync(dir).filter((name) => name.endsWith('.feature'))) {
    const todo = new Set<string>();
    const all = new Set<string>();
    let tags: string[] = [];
    for (const raw of readFileSync(join(dir, file), 'utf8').split('\n')) {
      const line = raw.trim();
      if (line.startsWith('@')) {
        tags = tags.concat(line.split(/\s+/));
        continue;
      }
      const scenario = line.match(/^Scenario(?: Outline)?:\s*(.+)$/);
      if (scenario) {
        all.add(scenario[1].trim());
        if (tags.includes('@todo')) todo.add(scenario[1].trim());
      }
      // 주석·빈 줄은 태그 줄 사이에 올 수 있어 태그를 유지하고, 그 밖의 줄을 만나면 비운다.
      if (line !== '' && !line.startsWith('#')) tags = [];
    }
    copies.set(file, { todo, all });
  }
  return copies;
}

/** 이 시나리오를 건너뛸 이유. 실행해야 하면 null. */
export function skipReason(copies: ReturnType<typeof readCopies>, featureFile: string, scenarioName: string): string | null {
  if (!copies) return null;
  const copy = copies.get(featureFile);
  if (!copy || !copy.all.has(scenarioName)) return 'frontend 복사본에 없는 시나리오(아직 구현 전)';
  if (copy.todo.has(scenarioName)) return 'frontend 복사본에 @todo가 있는 시나리오(아직 구현 전)';
  return null;
}

const copies = readCopies(FRONTEND_FEATURES_DIR);

export const test = base.extend<{ skipUnimplemented: void; webMetrics: void }, { hideListed: void }>({
  // RESULTS_DIR가 있으면 화면 표시 시간과 브라우저가 부른 /api/ 응답 시간을 web.jsonl에 남긴다(scripts/metrics_summary.py).
  // 화면 시간은 page.goto 등으로 새 문서를 열 때마다 하나다(ms, 페이지 열기 시작 기준). 테스트가 곧바로 다음 화면으로 넘어가도 남게
  // LCP는 브라우저가 알려 올 때마다 받아 두고, 문서(timeOrigin)별로 모아 테스트 끝에 쓴다. 기록 실패는 버린다. 파일 비우기는 playwright.config.ts.
  webMetrics: [
    async ({ page }, use) => {
      const dir = process.env.RESULTS_DIR;
      if (!dir) return use();
      const write = (record: object) => appendFileSync(join(dir, 'web.jsonl'), `${JSON.stringify(record)}\n`);
      const pages = new Map<number, Record<string, unknown>>();
      const merge = (id: number, values: object) => pages.set(id, { ...pages.get(id), ...values });
      await page.exposeBinding('__qaLcp', (_source, id: number, lcp: number) => merge(id, { lcp }));
      await page.addInitScript(() => {
        new PerformanceObserver((list) => {
          (window as unknown as { __qaLcp: (id: number, lcp: number) => void }).__qaLcp(performance.timeOrigin, list.getEntries().at(-1)!.startTime);
        }).observe({ type: 'largest-contentful-paint', buffered: true });
      });
      page.on('load', async () => {
        const nav = await page
          .evaluate(() => {
            const n = performance.getEntriesByType('navigation')[0] as PerformanceNavigationTiming | undefined;
            return n && { id: performance.timeOrigin, path: location.pathname, ttfb: n.responseStart, dcl: n.domContentLoadedEventEnd, load: n.loadEventEnd };
          })
          .catch(() => undefined);
        if (nav) merge(nav.id, { path: nav.path, ttfb: nav.ttfb, dcl: nav.dcl, load: nav.load });
      });
      page.on('requestfinished', async (request) => {
        const url = new URL(request.url());
        if (!url.pathname.startsWith('/api/')) return;
        const response = await request.response().catch(() => null);
        write({ kind: 'api', method: request.method(), path: url.pathname, status: response?.status() ?? 0, ms: Math.round(request.timing().responseEnd) });
      });
      await use();
      // load까지 가지 못한 문서(path 없음)는 뺀다.
      for (const record of pages.values()) if (record.path) write({ kind: 'page', lcp: null, ...record });
    },
    { auto: true },
  ],

  // 워커가 끝날 때 테스트가 진열한 상품을 내린다(support.ts listedProducts). 주소는 playwright.config.ts baseURL과 같다.
  hideListed: [
    async ({ playwright }, use) => {
      await use();
      const request = await playwright.request.newContext({ baseURL: process.env.FRONTEND_URL ?? 'http://localhost:3000' });
      try {
        const failed = await hideListedProducts(request);
        if (failed.length) console.warn(`테스트 상품을 내리지 못함: ${failed.join(', ')}`);
      } finally {
        await request.dispose();
      }
    },
    { scope: 'worker', auto: true },
  ],
  skipUnimplemented: [
    async ({ $testInfo, $bddContext }, use) => {
      // titlePath: [파일, Feature, 시나리오 이름(, Examples 행)]. 원본 .feature 파일 이름으로 복사본을 찾는다.
      const [, , scenarioName] = $testInfo.titlePath;
      const reason = skipReason(copies, basename($bddContext.featureUri), scenarioName);
      $testInfo.skip(reason !== null, reason ?? '');
      await use();
    },
    { auto: true },
  ],
});

export const { Given, When, Then } = createBdd(test);
