/** Public draft UI evidence only. This never verifies production administrator writes. */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';
import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {validate} from '../../assets/js/draft-board-core.mjs';

const require = createRequire(import.meta.url);
export function playwright() {
  return require(process.env.KVL_PLAYWRIGHT_PATH || 'playwright');
}
const digest = bytes => createHash('sha256').update(bytes).digest('hex');
const fontPrefixes = ['/gh/orioncactus/pretendard/dist/web/static/',
  '/gh/orioncactus/pretendard/packages/pretendard/dist/web/static/'];
export function allowedPublicFont(url, method) {
  if (method !== 'GET' || url.origin !== 'https://cdn.jsdelivr.net' || url.username || url.password || url.search) return false;
  const prefix = fontPrefixes.find(value=>url.pathname.startsWith(value));
  if (!prefix) return false;
  const resource = url.pathname.slice(prefix.length);
  return resource === 'pretendard.css' ||
    /^(woff2|woff)\/Pretendard-(Thin|ExtraLight|Light|Regular|Medium|SemiBold|Bold|ExtraBold|Black)\.(woff2|woff)$/.test(resource) &&
      resource.split('/')[0] === resource.split('.').at(-1);
}

/** Ask the browser's own font matching algorithm which faces each rendered weight uses. */
export async function observePublicFonts(page) {
  return page.evaluate(async () => {
    const family = value => value.split(',')[0].replace(/["']/g, '').trim();
    const primaryFamily = document.querySelector('#draftBoard') ? family(getComputedStyle(document.querySelector('#draftBoard')).fontFamily) : null;
    const weights = [...new Set([...document.querySelectorAll('body *')].filter(el=>
      el.getClientRects().length && [...el.childNodes].some(n=>n.nodeType===Node.TEXT_NODE && n.textContent.trim()) &&
      family(getComputedStyle(el).fontFamily)==='Pretendard').map(el=>getComputedStyle(el).fontWeight))].sort();
    const describe = face => ({family: face.family.replace(/["']/g, ''), weight: face.weight, style: face.style, status: face.status});
    let timer;
    const checks = await Promise.race([
      Promise.all(weights.map(async weight => {
        try {
          const faces = await document.fonts.load(`${weight} 16px "Pretendard"`, '배구 KVL 0123456789');
          return {weight, outcome: faces.length && faces.every(face=>face.status==='loaded') ? 'PASS' : 'NOT VERIFIED', faces:faces.map(describe)};
        } catch { return {weight, outcome:'NOT VERIFIED', reason:'FONT_LOAD_ERROR', faces:[]}; }
      })).then(async checks=>{await document.fonts.ready; return checks;}),
      new Promise(resolve=>{timer=setTimeout(()=>resolve(null),15000);}),
    ]);
    clearTimeout(timer);
    return {primary_family: primaryFamily, requested_weights:weights, checks,
      font_set_status:document.fonts.status,
      faces:[...document.fonts].filter(face=>face.family.replace(/["']/g,'')==='Pretendard').map(describe)};
  });
}

export function verifyPublicResources(guard, fonts) {
  if (!guard || !['non_read_attempts','blocked_count','websockets_blocked'].every(key=>Number.isInteger(guard[key]) && guard[key]>=0)) {
    return {outcome:'NOT VERIFIED', reason:'NETWORK_GUARD_UNVERIFIED'};
  }
  if (guard.non_read_attempts > 0) return {outcome:'FAIL', reason:'NON_READ_REQUEST_BLOCKED'};
  if (guard.blocked_count > 0 || guard.websockets_blocked > 0) return {outcome:'NOT VERIFIED', reason:'RESOURCE_OR_WEBSOCKET_BLOCKED'};
  if (!fonts || fonts.primary_family !== 'Pretendard' || fonts.font_set_status !== 'loaded' ||
      !fonts.faces?.length || !fonts.requested_weights?.length || !Array.isArray(fonts.checks) ||
      fonts.checks.length !== fonts.requested_weights.length || fonts.faces.some(face=>['error','loading'].includes(face.status))) {
    return {outcome:'NOT VERIFIED', reason:'REQUIRED_FONT_UNVERIFIED'};
  }
  const checked = fonts.checks.map(check=>check.weight).sort();
  if (new Set(checked).size !== checked.length || JSON.stringify(checked) !== JSON.stringify([...fonts.requested_weights].sort()) ||
      fonts.checks.some(check=>check.outcome !== 'PASS' || !check.faces?.length ||
        check.faces.some(face=>face.family !== 'Pretendard' || face.status !== 'loaded'))) {
    return {outcome:'NOT VERIFIED', reason:'REQUIRED_FONT_UNVERIFIED'};
  }
  return {outcome:'PASS', reason:null};
}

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
  const evidence = {allowed_reads: 0, blocked_count: 0, blocked: [], non_read_attempts: 0, websockets_blocked: 0};
  await context.routeWebSocket('**', socket => {
    evidence.websockets_blocked++;
    socket.close();
  });
  await context.route('**/*', async route => {
    const request = route.request(), url = new URL(request.url()), method = request.method();
    let reason = !['GET', 'HEAD'].includes(method) ? 'NON_READ_METHOD' :
      !origins.has(url.origin) && !allowedPublicFont(url, method) ? 'ORIGIN_NOT_ALLOWED' : null;
    if (!reason && url.origin === 'https://api.github.com' &&
        (!publicGithubPath.test(url.pathname) || url.searchParams.get('ref') !== 'data/draft-board' ||
          [...url.searchParams.keys()].some(key => key !== 'ref') || request.headers().authorization)) {
      reason = 'GITHUB_READ_SCOPE';
    }
    if (reason) {
      if (reason === 'NON_READ_METHOD') evidence.non_read_attempts++;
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

export function decodePublicModel(bytes, {kind, gender, sourcePath, ref = null}) {
  const division = gender === 'M' ? 'men' : 'women';
  assert.ok(['M', 'W'].includes(gender), 'Requested division must be known');
  assert.equal(sourcePath, `data/drafts/2026-27/${division}.json`, 'Observed source path must match requested division');
  let modelBytes = Buffer.from(bytes), gitBlobSHA = null;
  if (kind === 'runtime') {
    assert.equal(ref, 'data/draft-board', 'Runtime source branch must match the approved storage boundary');
    const record = JSON.parse(modelBytes);
    assert.equal(typeof record.content, 'string', 'GitHub response must contain source bytes');
    modelBytes = Buffer.from(record.content.replace(/\s/g, ''), 'base64');
    gitBlobSHA = createHash('sha1').update(`blob ${modelBytes.length}\0`).update(modelBytes).digest('hex');
    assert.equal(record.sha, gitBlobSHA, 'GitHub content identity must match the decoded model bytes');
  } else assert.equal(kind, 'static', 'Observed source kind must be runtime or static');
  const model = validate(JSON.parse(modelBytes));
  assert.equal(model.season, '2026-27', 'Source season must match the requested season');
  assert.equal(model.division, gender, 'Source division must match the requested division');
  return {model, evidence: {kind, path: sourcePath, ref, git_blob_sha: gitBlobSHA,
    model_sha256: digest(modelBytes), revision: model.revision, original_rights: model.picks.length}};
}

/** Keep payloads in memory only. Evidence contains source hashes/IDs, never full JSON/audit records. */
export function observePublicModels(page, {siteOrigin}) {
  const pending = [], records = [], indexes = [];
  page.on('response', response => {
    if (response.status() !== 200) return;
    const url = new URL(response.url()), rel = url.pathname.slice(1);
    const runtime = url.origin === 'https://api.github.com' && publicGithubPath.test(url.pathname);
    const seed = url.origin === siteOrigin && /^data\/drafts\/2026-27\/(men|women)\.json$/.test(rel);
    const index = url.origin === siteOrigin && rel === 'data/drafts/index.json';
    if (!runtime && !seed && !index) return;
    pending.push((async () => {
      try {
        const bytes = await response.body();
        if (index) { indexes.push(JSON.parse(bytes)); return; }
        const sourcePath = runtime ? url.pathname.split('/contents/')[1] : rel;
        records.push(decodePublicModel(bytes, {kind: runtime ? 'runtime' : 'static',
          gender: sourcePath.endsWith('/men.json') ? 'M' : 'W', sourcePath,
          ref: runtime ? url.searchParams.get('ref') : null}));
      } catch { records.push({invalid: true}); }
    })());
  });
  return {async select(gender, runtime) {
    await Promise.all(pending);
    assert.equal(indexes.length, 1, 'One deployed source configuration must be observed');
    const index = indexes[0], sourcePath = `data/drafts/2026-27/${gender === 'M' ? 'men' : 'women'}.json`;
    assert.deepEqual(index.storage, {repository:'kvolleylab/kvolleylab',branch:'data/draft-board',mode:'github'}, 'Storage boundary must remain unchanged');
    assert.equal(index.seasons.find(x=>x.season==='2026-27')?.divisions[gender]?.state, sourcePath);
    assert.equal(records.some(x=>x.invalid), false, 'Observed draft source must have valid integrity and identity');
    const matches = records.filter(x=>x.model.division===gender && x.evidence.kind===(runtime?'runtime':'static'));
    assert.equal(matches.length, 1, 'Exactly one matching rendered model must be observed');
    return matches[0];
  }};
}

export function verifyPublicRepresentation(model, observed) {
  validate(model);
  assert.equal(model.picks.length, 28, 'Original model must retain all 28 permanent rights');
  assert.equal(new Set(model.picks.map(x=>x.id)).size, 28, 'Original model right identities must be unique');
  const fourth = model.picks.filter(x=>x.round===4);
  const hideFourth = fourth.length===model.teams.length && fourth.every(x=>x.result.status==='passed');
  const expected = model.picks.filter(x=>!hideFourth || x.round!==4).map(x=>x.id).sort();
  assert.equal(observed.gender, model.division, 'Requested division must render');
  assert.deepEqual([...observed.right_ids].sort(), expected, 'Visible rights must exactly match the original model and approved fourth-round policy');
  assert.equal(observed.public_error, false, 'Public draft must render without a load error');
  assert.equal(observed.admin_hidden, true, 'Anonymous page must not expose the authenticated toolbar');
  assert.equal(observed.admin_load_hidden, true, 'Anonymous page must not expose administrator reload controls');
  assert.equal(observed.unlabelled_edit_controls, 0, 'Anonymous page must not expose unidentified editing controls');
  assert.deepEqual(observed.actions.filter(x=>!['right-detail','trade-detail'].includes(x)), [], 'Anonymous page must not expose mutation actions');
  assert.ok(observed.scroll_width <= observed.document_width + 1, 'Document must not overflow horizontally');
  return {original_rights: model.picks.length, visible_rights: expected.length,
    fourth_round_hidden: hideFourth, expected_right_ids: expected};
}

export async function inspectPublicDraft(page, gender, models) {
  await page.waitForFunction(() => document.querySelector('#draftBoard')?.getAttribute('aria-busy') === 'false', null, {timeout: 20000});
  await page.waitForFunction(() => document.fonts.status === 'loaded', null, {timeout: 15000});
  const state = await page.evaluate(() => ({
    gender: document.body.dataset.gender,
    right_ids: [...document.querySelectorAll('#draftBoard [data-right]')].map(x=>x.dataset.right),
    document_width: document.documentElement.clientWidth,
    scroll_width: document.documentElement.scrollWidth,
    public_error: !document.querySelector('#draftError').hidden,
    admin_hidden: document.querySelector('#adminBar').hidden,
    admin_load_hidden: document.querySelector('#adminLoadBar').hidden,
    unlabelled_edit_controls: document.querySelectorAll('#draftBoard .db-edit:not([data-action])').length,
    actions: [...document.querySelectorAll('#draftBoard [data-action]')].map(x=>x.dataset.action),
    runtime_read_confirmed: document.querySelector('#saveStatus').textContent.startsWith('저장소 확인 완료'),
    rendered_revision: Number(document.querySelector('#saveStatus').textContent.match(/버전 (\d+)/)?.[1] ?? NaN),
    source_fallback: document.querySelector('#saveStatus').textContent.includes('저장소 연결 지연'),
  }));
  assert.equal(state.gender, gender, 'Requested division must render');
  assert.equal(state.public_error, false, 'Public draft must render without a load error');
  assert.ok(state.runtime_read_confirmed !== state.source_fallback, 'Rendered model source must be unambiguous');
  const source = await models.select(gender, state.runtime_read_confirmed);
  if (state.runtime_read_confirmed) assert.equal(state.rendered_revision, source.model.revision, 'Rendered revision must match the observed source');
  state.representation = verifyPublicRepresentation(source.model, state);
  state.source = source.evidence;
  // Public detail controls share a CSS class with editors; verify their actual read-only behavior.
  for (const action of ['right-detail', 'trade-detail']) {
    const button = page.locator(`#draftBoard [data-action="${action}"]`).first();
    if (!await button.count()) continue;
    await button.click();
    assert.equal(await page.locator('#editor').evaluate(x=>x.open), true);
    assert.equal(await page.locator('#editor form, #editor input, #editor textarea, #editor select').count(), 0, 'Public details must contain no editable form');
    await page.locator('#editorClose').click();
  }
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
      const models = observePublicModels(page, {siteOrigin: report.base_url});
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
      let result, fonts;
      try {
        const response = await page.goto(`${report.base_url}/v-league-draft.html?season=2026-27&gender=${gender}`, {waitUntil: 'domcontentloaded', timeout: 25000});
        assert.equal(response?.status(), 200, 'Public page must return HTTP 200');
        const observed = await inspectPublicDraft(page, gender, models);
        for (const section of ['#draftResults', '#draftDraws', '#draftTrades']) {
          if (await page.locator(section).count()) await page.locator(section).scrollIntoViewIfNeeded();
        }
        await page.evaluate(() => window.scrollTo(0, 0));
        fonts = await observePublicFonts(page);
        const screenshot = `${gender}-${width}.png`;
        await page.screenshot({path: path.join(output, screenshot), fullPage: true});
        result = {id, outcome: 'PASS', observed, screenshot, screenshot_sha256: digest(await fs.readFile(path.join(output, screenshot)))};
      } catch (error) {
        result = {id, outcome: error.code === 'ERR_ASSERTION' ? 'FAIL' : 'NOT VERIFIED', error_kind: error.name,
          network_error: String(error.message).match(/net::[A-Z_]+/)?.[0] || null,
          note: error.code === 'ERR_ASSERTION' ? String(error.message).split('\n')[0].slice(0,180) : 'Public browser observation did not complete'};
        try {
          result.diagnostics = await page.evaluate(() => ({
            board_busy: document.querySelector('#draftBoard')?.getAttribute('aria-busy') ?? null,
            right_count: document.querySelectorAll('#draftBoard [data-right]').length,
            public_error: document.querySelector('#draftError') ? !document.querySelector('#draftError').hidden : null,
          }));
          const screenshot = `${gender}-${width}-failure.png`;
          await page.screenshot({path: path.join(output, screenshot), fullPage: true, timeout: 5000});
          result.screenshot = screenshot; result.screenshot_sha256 = digest(await fs.readFile(path.join(output, screenshot)));
        } catch { result.diagnostics_unavailable = true; }
      } finally {
        await Promise.allSettled(pending);
        await context.close(); // Freeze guard evidence before deciding the result.
        result.asset_verification = verifyObservedAssets(assets, [...tracked]);
        if (result.outcome === 'PASS' && result.asset_verification.outcome !== 'PASS') {
          result.outcome = 'NOT VERIFIED';
          result.note = 'All five deployed page/module bytes must match the local review target';
        }
        result.resource_verification = verifyPublicResources(guard, fonts);
        if (result.resource_verification.outcome === 'FAIL' ||
            result.outcome === 'PASS' && result.resource_verification.outcome !== 'PASS') {
          result.outcome = result.resource_verification.outcome;
          result.note = result.resource_verification.reason;
        }
        result.fonts = fonts || null;
        result.assets = assets; result.network_guard = guard;
        result.duration_seconds = (Date.now() - started) / 1000;
        report.results.push(result);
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
