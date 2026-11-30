/** Public draft UI evidence only. This never verifies production administrator writes. */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';
import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const require = createRequire(import.meta.url);
export function playwright() {
  return require(process.env.KVL_PLAYWRIGHT_PATH || 'playwright');
}
const digest = bytes => createHash('sha256').update(bytes).digest('hex');
const publicGithubPath = /^\/repos\/kvolleylab\/kvolleylab\/contents\/data\/drafts\/2026-27\/(?:men|women)\.json$/;

export function verifyObservedAssets(assets, required) {
  const missing = required.filter(name => !assets.some(x => x.path === name));
  const mismatched = [...new Set(assets.filter(x => !/^[a-f0-9]{64}$/.test(x.deployed_sha256 || '') ||
    x.deployed_sha256 !== x.local_sha256).map(x => x.path))];
  return {outcome: missing.length || mismatched.length ? 'NOT VERIFIED' : 'PASS',
    required_count: required.length, observed_unique_count: new Set(assets.map(x => x.path)).size, missing, mismatched};
}

/** Install before navigation. No cookies, auth state, credentials, or tokens are supplied. */
export async function installReadOnlyGuard(context, {allowedOrigins}) {
  const origins = new Set(allowedOrigins);
  const evidence = {allowed_reads: 0, blocked_count: 0, blocked: [], websockets_blocked: 0};
  await context.routeWebSocket('**', socket => {
    evidence.websockets_blocked++;
    socket.close();
  });
  await context.route('**/*', async route => {
    const request = route.request(), url = new URL(request.url()), method = request.method();
    let reason = !['GET', 'HEAD'].includes(method) ? 'NON_READ_METHOD' :
      !origins.has(url.origin) ? 'ORIGIN_NOT_ALLOWED' : null;
    if (!reason && url.origin === 'https://api.github.com' &&
        (!publicGithubPath.test(url.pathname) || request.headers().authorization)) {
      reason = 'GITHUB_READ_SCOPE';
    }
    if (reason) {
      evidence.blocked_count++;
      if (evidence.blocked.length < 100) evidence.blocked.push({method, origin: url.origin, path: url.pathname, reason});
      await route.abort('blockedbyclient');
      return;
    }
    evidence.allowed_reads++;
    await route.continue();
  });
  return evidence;
}

export async function inspectPublicDraft(page, gender) {
  await page.waitForFunction(() => document.querySelectorAll('#draftBoard [data-right]').length === 28, null, {timeout: 20000});
  await page.evaluate(() => document.fonts.ready);
  const state = await page.evaluate(() => ({
    gender: document.body.dataset.gender,
    rights: document.querySelectorAll('#draftBoard [data-right]').length,
    unique_rights: new Set([...document.querySelectorAll('#draftBoard [data-right]')].map(x => x.dataset.right)).size,
    document_width: document.documentElement.clientWidth,
    scroll_width: document.documentElement.scrollWidth,
    public_error: !document.querySelector('#draftError').hidden,
    admin_hidden: document.querySelector('#adminBar').hidden,
    edit_controls: document.querySelectorAll('#draftBoard .db-edit').length,
    runtime_read_confirmed: document.querySelector('#saveStatus').textContent.startsWith('저장소 확인 완료'),
    source_fallback: document.querySelector('#saveStatus').textContent.includes('저장소 연결 지연'),
  }));
  assert.equal(state.gender, gender, 'Requested division must render');
  assert.equal(state.unique_rights, 28, 'All original rights must remain distinct');
  assert.equal(state.public_error, false, 'Public draft must render without a load error');
  assert.equal(state.admin_hidden, true, 'Anonymous page must not expose the authenticated toolbar');
  assert.equal(state.edit_controls, 0, 'Anonymous page must not expose editing controls');
  assert.ok(state.scroll_width <= state.document_width + 1, 'Document must not overflow horizontally');
  await page.locator('#adminOpen').click();
  assert.equal(await page.locator('#editor').evaluate(x => x.open), true);
  assert.equal(await page.locator('#draftForm input[name="token"]').getAttribute('type'), 'password');
  assert.equal(await page.locator('#draftForm input[name="token"]').inputValue(), '');
  await page.locator('#editorClose').click();
  assert.equal(await page.locator('#editor').evaluate(x => x.open), false);
  return state;
}

export async function runPublicAudit({root, output}) {
  root = path.resolve(root); output = path.resolve(output);
  if (output === root || output.startsWith(root + path.sep)) throw new Error('Evidence output must be outside the repository');
  await fs.mkdir(output, {recursive: true});
  const report = {schema_version: 1, kind: 'draft-public-ui-read-only', started_at: new Date().toISOString(),
    base_url: 'https://kvolleylab.com', results: [],
    required_live_admin_storage: {id: 'draft:live-admin-storage', outcome: 'NOT RUN',
      reason: 'Production administrator authentication, GitHub Contents PUT and readback were not performed.'}};
  const browser = await playwright().chromium.launch({headless: true});
  try {
    for (const width of [1440, 390, 360]) for (const gender of ['M', 'W']) {
      const started = Date.now(), id = `draft:public-ui:${gender}:${width}`;
      const context = await browser.newContext({viewport: {width, height: 1000}, serviceWorkers: 'block'});
      const guard = await installReadOnlyGuard(context, {allowedOrigins: ['https://kvolleylab.com', 'https://api.github.com']});
      const page = await context.newPage(), assets = [], pending = [];
      const tracked = new Set(['v-league-draft.html', 'assets/js/draft-board-page.mjs', 'assets/js/draft-board-store.mjs',
        'assets/js/draft-board-core.mjs', 'assets/js/draft-board-render.mjs']);
      page.on('response', response => {
        const url = new URL(response.url()), rel = url.pathname.slice(1);
        if (url.origin !== report.base_url || !tracked.has(rel) || response.status() !== 200) return;
        pending.push((async () => {
          try {
            const bytes = await response.body(), local = await fs.readFile(path.join(root, rel));
            assets.push({path: rel, deployed_sha256: digest(bytes), local_sha256: digest(local), matches_local: digest(bytes) === digest(local)});
          } catch { assets.push({path: rel, outcome: 'NOT VERIFIED'}); }
        })());
      });
      let result;
      try {
        const response = await page.goto(`${report.base_url}/v-league-draft.html?season=2026-27&gender=${gender}`, {waitUntil: 'domcontentloaded', timeout: 25000});
        assert.equal(response?.status(), 200, 'Public page must return HTTP 200');
        const observed = await inspectPublicDraft(page, gender);
        for (const section of ['#draftResults', '#draftDraws', '#draftTrades']) {
          if (await page.locator(section).count()) await page.locator(section).scrollIntoViewIfNeeded();
        }
        await page.evaluate(() => window.scrollTo(0, 0));
        const screenshot = `${gender}-${width}.png`;
        await page.screenshot({path: path.join(output, screenshot), fullPage: true});
        result = {id, outcome: 'PASS', observed, screenshot, screenshot_sha256: digest(await fs.readFile(path.join(output, screenshot)))};
      } catch (error) {
        result = {id, outcome: error.code === 'ERR_ASSERTION' ? 'FAIL' : 'NOT VERIFIED', error_kind: error.name,
          network_error: String(error.message).match(/net::[A-Z_]+/)?.[0] || null,
          note: error.code === 'ERR_ASSERTION' ? String(error.message).split('\n')[0].slice(0,180) : 'Public browser observation did not complete'};
      } finally {
        await Promise.allSettled(pending);
        result.asset_verification = verifyObservedAssets(assets, [...tracked]);
        if (result.outcome === 'PASS' && result.asset_verification.outcome !== 'PASS') {
          result.outcome = 'NOT VERIFIED';
          result.note = 'All five deployed page/module bytes must match the local review target';
        }
        result.assets = assets; result.network_guard = guard;
        result.duration_seconds = (Date.now() - started) / 1000;
        report.results.push(result);
        await context.close();
        await fs.writeFile(path.join(output, 'report.json'), JSON.stringify(report, null, 2) + '\n');
        console.log(JSON.stringify({id, outcome: result.outcome, runtime_read_confirmed: result.observed?.runtime_read_confirmed, duration_seconds: result.duration_seconds}));
      }
    }
  } finally { await browser.close(); }
  report.finished_at = new Date().toISOString();
  report.public_ui_outcome = report.results.every(x => x.outcome === 'PASS') ? 'PASS' : report.results.some(x => x.outcome === 'FAIL') ? 'FAIL' : 'NOT VERIFIED';
  report.runtime_read_outcome = report.results.every(x => x.observed?.runtime_read_confirmed) ? 'PASS' : 'NOT VERIFIED';
  report.production_writes_performed = false;
  await fs.writeFile(path.join(output, 'report.json'), JSON.stringify(report, null, 2) + '\n');
  return report;
}

if (process.argv[1] && fileURLToPath(import.meta.url) === path.resolve(process.argv[1])) {
  const args = process.argv.slice(2), root = args.includes('--root') ? args[args.indexOf('--root') + 1] : '.';
  const output = args.includes('--output') ? args[args.indexOf('--output') + 1] : null;
  if (!output) throw new Error('--output outside the repository is required');
  const report = await runPublicAudit({root, output});
  console.log(JSON.stringify({public_ui_outcome: report.public_ui_outcome, runtime_read_outcome: report.runtime_read_outcome,
    required_live_admin_storage: report.required_live_admin_storage.outcome}));
  process.exitCode = report.public_ui_outcome === 'PASS' ? 0 : 1;
}
