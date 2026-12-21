import { isDeepStrictEqual } from 'node:util';
import { createHash } from 'node:crypto';
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { execFileSync } from 'node:child_process';
import { createRequire } from 'node:module';
import { mergeResults, validateAgainstCatalog } from '../assets/js/draft-history-v1.mjs';
import { joinApplicants } from '../assets/js/draft-applicants-core.mjs';
const require = createRequire(import.meta.url),
  { JSDOM, VirtualConsole } = require(process.env.KVL_JSDOM_PATH || 'jsdom'),
  root = path.resolve(new URL('..', import.meta.url).pathname),
  read = (p) => fs.readFileSync(path.join(root, p), 'utf8'),
  base = '7f5b90109c912ee1cdaa93c463a5d667a1a95bdb';
const original = (p) => execFileSync('git', ['show', `${base}:${p}`], { cwd: root, encoding: 'utf8' }),
  data = JSON.parse(read('data/draft-applicants/2026-27/applicants.json')),
  mapping = JSON.parse(read('data/draft-applicants/2026-27/player-links.json')),
  rows = joinApplicants(data, mapping);
// Reproduce the 2026-10-24 migration with the matching scripts and inputs.
const reviewedCommit = '9e91dade1efa8086627c345e76c7151a2ee7f087';
const reviewed = (file) =>
  execFileSync('git', ['show', reviewedCommit + ':' + file], {
    cwd: root,
    encoding: 'utf8',
    maxBuffer: 8 * 1024 * 1024,
  });
function setup(html, url = 'players.html', overrides = {}, source = read) {
  const errors = [],
    vc = new VirtualConsole();
  vc.on('jsdomError', (e) => {
    if (!e.message.includes('navigation')) errors.push(e.message);
  });
  vc.on('error', (...e) => errors.push(e.map(String).join(' ')));
  const dom = new JSDOM(html, {
      url: 'https://kvolleylab.com/' + url,
      runScripts: 'outside-only',
      pretendToBeVisual: true,
      virtualConsole: vc,
    }),
    w = dom.window;
  w.Blob = Blob;
  w.Response = Response;
  w.DecompressionStream = DecompressionStream;
  w.scrollTo = () => {};
  w.HTMLElement.prototype.scrollIntoView = function () {};
  w.HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  w.HTMLDialogElement.prototype.close = function () {
    this.open = false;
    this.dispatchEvent(new w.Event('close'));
  };
  w.fetch = async (input) => {
    const u = new URL(typeof input === 'string' ? input : input.url, w.location.href),
      file = u.pathname.replace(/^\//, '');
    if (file in overrides) return overrides[file]();
    try {
      return new Response(source(file), { status: 200 });
    } catch {
      return new Response('', { status: 404 });
    }
  };
  const modules = new Map();
  function load(file) {
    if (!modules.has(file)) {
      const clean = file.split(/[?#]/, 1)[0];
      const source =
        clean === 'assets/js/kvl-supabase-browser-v1.mjs'
          ? 'export const supabase={auth:{getSession:async()=>({data:{session:null}}),onAuthStateChange(){}},functions:{invoke:async()=>({data:null,error:{message:"anonymous"}})}}'
          : read(clean);
      modules.set(
        file,
        new vm.SourceTextModule(source, { context: dom.getInternalVMContext(), identifier: file }),
      );
    }
    return modules.get(file);
  }
  async function module(file) {
    const m = load(file);
    if (m.status === 'unlinked')
      await m.link((spec, ref) => load(path.posix.join(path.posix.dirname(ref.identifier), spec)));
    return m;
  }
  return {
    dom,
    w,
    d: w.document,
    errors,
    async run(file) {
      const m = await module(file);
      await m.evaluate();
      return m.namespace;
    },
    eval(file) {
      w.eval(source(file));
    },
    close() {
      w.close();
    },
    change(selector, value) {
      const el = w.document.querySelector(selector);
      el.value = value;
      el.dispatchEvent(new w.Event('change', { bubbles: true }));
    },
    click(selector) {
      w.document.querySelector(selector).click();
    },
  };
}
async function catalogApp(url = 'players.html', overrides = {}, source = read) {
  const a = setup(source(url.split('?')[0]), url, overrides, source);
  a.eval('assets/js/player-school-master-v2.js');
  a.eval('assets/js/player-school-master-compat-v2.js');
  if (source === read && url.startsWith('players.html')) {
    for (const file of [
      'player-id-collision-quarantine-v1',
      'kvl-pro-current-master-v1',
      'kvl-vleague-draft-bridge-v1',
      'kvl-common-player-profile-v1',
      'kvl-vleague-profile-enrichment-v1',
    ])
      a.eval('assets/js/' + file + '.js');
  }
  a.eval('assets/js/player-search-v2.js');
  a.catalog = await a.w.KVLPlayerCatalogReady;
  return a;
}
test('live search keeps every university and international identity separate', async () => {
  const a = await catalogApp();
  try {
    const ids = new Map(a.catalog.map((p) => [p.playerId, p]));
    assert.equal(ids.size, a.catalog.length);
    for (const [file, n] of [
      ['229_v2', 229],
      ['international_v1', 221],
    ]) {
      const source = JSON.parse(read('data/master/player_master_' + file + '.json'));
      assert.equal(source.length, n);
      for (const row of source) {
        const p = ids.get(row.system.player_id);
        assert.ok(p, row.system.player_id);
        assert.equal(p.nameKo, row.identity.name_ko, row.system.player_id);
      }
    }
  } finally {
    a.close();
  }
});
let catalog;
test('2026-10-24 data bridge preserves all 1842 IDs and the original renderer after reviewed name corrections', async () => {
  const a = setup(original('players.html'), 'players.html', {}, reviewed),
    b = await catalogApp('players.html', {}, reviewed);
  try {
    a.eval('assets/js/player-school-master-v2.js');
    a.eval('assets/js/player-school-master-compat-v2.js');
    a.w.eval(
      original('assets/js/player-search-v2.js').replace(
        'players=[...master,...nationalFallback];',
        'players=[...master,...nationalFallback];window.__catalog=players;',
      ),
    );
    for (let n = 0; n < 100 && !a.w.__catalog; n++) await new Promise((r) => setTimeout(r, 5));
    catalog = JSON.parse(JSON.stringify(b.catalog));
    const normalized = catalog.map(({ sourceIds, sourceRef, rosterHistory, ...p }) => p); // Avoid constructing a full Node assertion diff for thousands of player objects.
    assert.ok(
      isDeepStrictEqual(normalized, JSON.parse(JSON.stringify(a.w.__catalog))),
      'Catalog differs from the reviewed baseline',
    );
    assert.equal(catalog.length, 1842);
    assert.equal(new Set(catalog.map((p) => p.playerId)).size, 1842);
    assert.equal(a.d.querySelectorAll('.ps-card-link').length, 1842);
    assert.equal(validateAgainstCatalog(rows, catalog).filter((r) => r.player_id).length, 105);
  } finally {
    a.close();
    b.close();
  }
});
test('school and multiple grades combine; card/grid preserve filters; original compare attributes retained', async () => {
  const a = await catalogApp();
  try {
    await a.run('assets/js/player-workspace-v1.mjs');
    a.change('[name="level"]', 'university');
    a.change('#schoolFilter', '인하대학교');
    for (const g of ['3', '4']) {
      const x = a.d.querySelector(`[name="grade"][value="${g}"]`);
      x.checked = true;
      x.dispatchEvent(new a.w.Event('change', { bubbles: true }));
    }
    // The seventh upperclassman has a confirmed 2026-27 pro registration (158805-03).
    const pro = a.catalog.find((p) => p.playerId === 'KVL-P-000005');
    assert.deepEqual([pro.nameKo, pro.level, pro.school], ['이한샘', 'professional', 'KB손해보험']);
    const expected = [1, 2, 3, 4, 6, 7].map((n) => 'KVL-P-00000' + n);
    assert.deepEqual(
      [...new Set(Array.from(a.d.querySelectorAll('[data-profile]'), (x) => x.dataset.profile))].sort(),
      expected,
    );
    assert.equal(a.d.querySelector('#resultCount b').textContent, '6');
    const first = a.d.querySelector('[data-profile]');
    assert.match(first.href, /school%3D|school=/);
    assert.ok(a.d.querySelector('[data-compare-id]'));
    a.click('[data-layout="compact"]');
    assert.equal(a.d.querySelectorAll('.player-tile').length, 6);
    assert.equal(a.d.querySelector('.tile-school').textContent, '인하대학교');
    assert.equal(a.d.querySelectorAll('[name="grade"]:checked').length, 2);
    a.change('[name="level"]', 'high_school');
    assert.equal(a.d.querySelector('#schoolFilter').value, '');
    assert.ok(a.d.querySelector('[name="grade"][value="4"]').disabled);
  } finally {
    a.close();
  }
});
test('draft filter is exact verified link intersection; non-applicants survive general search', async () => {
  const a = await catalogApp();
  try {
    await a.run('assets/js/player-workspace-v1.mjs');
    a.change('#draftSeason', '2026-27');
    assert.match(a.d.querySelector('#resultCount').textContent, /105/);
    a.change('[name="gender"]', 'M');
    assert.match(a.d.querySelector('#resultCount').textContent, /53/);
    assert.ok(a.d.querySelector('#draftFilterStatus a'));
    a.change('#draftSeason', '');
    assert.ok(Number(a.d.querySelector('#resultCount b').textContent.replaceAll(',', '')) > 53);
  } finally {
    a.close();
  }
});
test('URL restores school, multiple grades, gender and compact view; modal uses canonical profile URL', async () => {
  const a = await catalogApp(
    'players.html?level=university&gender=M&school=' +
      encodeURIComponent('인하대학교') +
      '&grade=3&grade=4&layout=compact',
  );
  try {
    await a.run('assets/js/player-workspace-v1.mjs');
    assert.equal(a.d.querySelectorAll('.player-tile').length, 6);
    a.click('[data-profile]');
    assert.ok(a.d.querySelector('#profileDialog').open);
    const link = a.d.querySelector('#profileDialog .kvl-cpp-full-link');
    const target = new URL(link.href);
    assert.equal(target.pathname, '/player.html');
    assert.equal(target.searchParams.get('id'), a.d.querySelector('[data-profile]').dataset.profile);
    assert.ok(a.d.querySelector('#profileName').textContent.trim());
    a.click('[data-close="profileDialog"]');
    assert.equal(a.d.querySelector('#profileDialog').open, false);
    assert.equal(a.d.querySelectorAll('.player-tile').length, 6);
  } finally {
    a.close();
  }
});
test('production denies simulated accounts and all note writes without reading or modifying demo data', async () => {
  for (const page of ['players.html', 'draft-hub.html']) {
    const a = await catalogApp(page + '?mode=a');
    try {
      const sentinel = JSON.stringify({
        state: { accounts: { a: { notes: [{ memo: 'PRIVATE_TEST_SENTINEL' }] } } },
        who: 'a',
      });
      a.w.sessionStorage.setItem('kvl-player-prototype-session-v1', sentinel);
      await a.run(page === 'players.html' ? 'assets/js/player-workspace-v1.mjs' : 'assets/js/draft-hub-v2.mjs');
      assert.doesNotMatch(a.d.body.textContent, /PRIVATE_TEST_SENTINEL|회원 A|회원 B/);
      assert.equal(a.w.sessionStorage.getItem('kvl-player-prototype-session-v1'), sentinel);
      assert.equal(a.d.querySelectorAll('[data-account],dialog[open] textarea').length, 0);
      if (page === 'draft-hub.html') a.click('[data-layout="cards"]');
      a.click(page === 'players.html' ? '[data-save-player]' : '[data-save]');
      assert.ok(a.d.querySelector(page === 'players.html' ? '#accountDialog' : '#daAccountDialog').open);
      assert.match(
        a.d.querySelector(page === 'players.html' ? '#accountDialog' : '#daAccountDialog').textContent,
        /로그인|준비 중/,
      );
      assert.equal(a.w.sessionStorage.getItem('kvl-player-prototype-session-v1'), sentinel);
      assert.equal(a.d.querySelectorAll('dialog[open] textarea').length, 0);
    } finally {
      a.close();
    }
  }
});
test('unified hub has 59 men and 58 women, three modes and no links for all 12 pending records', async () => {
  const a = await catalogApp('draft-hub.html');
  try {
    await a.run('assets/js/draft-hub-v2.mjs');
    assert.equal(a.d.querySelectorAll('.da-official-roster tbody tr').length, 59);
    a.click('[data-layout="cards"]');
    assert.equal(a.d.querySelectorAll('.da-player-card').length, 59);
    a.click('[data-layout="compact"]');
    assert.equal(a.d.querySelectorAll('.da-compact-grid article').length, 59);
    a.click('[data-layout="table"]');
    assert.equal(a.d.querySelectorAll('tbody tr').length, 59);
    a.change('[name="match_status"]', 'needs_review');
    assert.equal(a.d.querySelectorAll('tbody tr').length, 1);
    assert.equal(a.d.querySelectorAll('tbody a[href*="player.html"]').length, 0);
    a.click('tbody [data-detail]');
    assert.equal(a.d.querySelectorAll('#daDetailContent a[href*="player.html"]').length, 0);
    a.click('[data-close="daDetailDialog"]');
    a.click('[data-gender="W"]');
    assert.equal(a.d.querySelectorAll('tbody tr').length, 58);
    assert.equal(a.d.body.dataset.gender, 'W');
    a.change('[name="match_status"]', 'unmatched');
    assert.equal(a.d.querySelectorAll('tbody tr').length, 6);
    assert.equal(a.d.querySelectorAll('tbody a[href*="player.html"]').length, 0);
  } finally {
    a.close();
  }
});
test('hub filters include university underclassmen, high-school and industrial entries', async () => {
  const a = await catalogApp('draft-hub.html?layout=table');
  try {
    await a.run('assets/js/draft-hub-v2.mjs');
    for (const [category, count] of [
      ['high_school', 5],
      ['industrial', 6],
      ['university', 48],
    ]) {
      a.change('[name="category"]', category);
      assert.equal(a.d.querySelectorAll('tbody tr').length, count);
    }
    for (const g of ['2', '3']) {
      a.d.querySelector(`[name="grade"][value="${g}"]`).checked = true;
    }
    a.change('[name="category"]', 'university');
    assert.equal(a.d.querySelectorAll('tbody tr').length, 18);
  } finally {
    a.close();
  }
});
test('profile adds independent history and safe return without deleting timeline sections', async () => {
  const row = rows.find((r) => r.player_id),
    a = setup(
      read('player.html'),
      'player.html?id=' +
        row.player_id +
        '&return=' +
        encodeURIComponent('draft-hub.html?season=2026-27&gender=M'),
    );
  try {
    a.eval('assets/js/player-school-master-v2.js');
    a.eval('assets/js/player-school-master-compat-v2.js');
    a.eval('assets/js/player-detail-v2.js');
    a.eval('assets/js/player-canonical-identity-v1.js');
    for (let n = 0; n < 100 && !a.d.querySelector('.pd-title'); n++) await new Promise((r) => setTimeout(r, 5));
    const before = a.d.querySelector('#playerArea').innerHTML;
    await a.run('assets/js/player-profile-integration-v1.mjs');
    assert.ok(a.d.querySelector('#playerArea').innerHTML.startsWith(before));
    assert.match(a.d.querySelector('#playerDraftHistory').textContent, /공식 참가 신청 확인/);
    assert.match(a.d.querySelector('.pd-draft-title').href, /draft-hub.html\?season=2026-27/);
    assert.match(a.d.querySelector('.pd-back').href, /draft-hub/);
    assert.equal(a.d.querySelectorAll('textarea').length, 0);
  } finally {
    a.close();
  }
});
test('external return URLs are rejected', async () => {
  const a = setup(read('player.html'), 'player.html?id=KVL-P-000001&return=https://evil.example');
  try {
    await a.run('assets/js/player-profile-integration-v1.mjs');
    assert.equal(new URL(a.d.querySelector('.pd-back').href).origin, 'https://kvolleylab.com');
  } finally {
    a.close();
  }
});
test('selection facts are separate; future result joins preserve application and affiliation', () => {
  const original = structuredClone(rows),
    r = rows[0],
    result = {
      season: r.season,
      results: [
        {
          applicant_id: r.applicant_id,
          season: r.season,
          status: 'selected',
          team: 'TEST_TEAM',
          round: 1,
          pick: 1,
          access_level: 'PUBLIC',
          record_status: 'VERIFIED',
          source_url: 'https://example.org/official-test',
          verified_at: '2099-01-01',
        },
      ],
    };
  const joined = mergeResults(rows, result, r.season);
  assert.equal(joined[0].affiliation, r.affiliation);
  assert.equal(joined[0].application_status, 'confirmed');
  assert.equal(joined[0].selection.status, 'selected');
  assert.deepEqual(rows, original);
  assert.throws(() =>
    mergeResults(rows, { ...result, results: [result.results[0], result.results[0]] }, r.season),
  );
  assert.throws(() =>
    mergeResults(rows, { ...result, results: [{ ...result.results[0], record_status: 'DRAFT' }] }, r.season),
  );
});
test('changed catalog identity fails closed without changing permanent IDs', () => {
  const r = rows.find((r) => r.player_id),
    catalog = [{ playerId: r.player_id, nameKo: '다른 이름', gender: r.gender }];
  const checked = validateAgainstCatalog([r], catalog);
  assert.equal(checked[0].player_id, null);
  assert.equal(checked[0].match_status, 'needs_review');
  assert.ok(r.player_id);
  assert.equal(
    validateAgainstCatalog([r], [{ playerId: r.player_id, nameKo: r.name, gender: r.gender, birthDate: '' }])[0]
      .player_id,
    null,
  );
});
test('2026-10-24 migration: all files outside the six reviewed identities and explicit link changes are byte-identical', () => {
  const before = JSON.parse(read('docs/validation/player-identity-20261024/before.json')),
    allowed = new Set([
      ...JSON.parse(read('docs/validation/player-identity-20261024/public-field-changes.json')).map(
        (x) => x.file,
      ),
      'data/changelog/player_corrections_v1.json',
      'data/draft-applicants/2026-27/player-links.json',
      'docs/KVL_DECISION_LOG.md',
      'README.md',
      'docs/CHANGELOG.md',
      'docs/ROADMAP.md',
      'docs/PROJECT_BOARD.md',
    ]);
  for (const [file, hash] of Object.entries(before.files)) {
    if (allowed.has(file)) continue;
    assert.equal(
      createHash('sha256')
        .update(
          execFileSync('git', ['show', reviewedCommit + ':' + file], {
            cwd: root,
            maxBuffer: 32 * 1024 * 1024,
          }),
        )
        .digest('hex'),
      hash,
      file,
    );
  }
  assert.ok(Object.keys(before.files).filter((p) => p.startsWith('data/')).length > 200);
});

test('draft source failure preserves general search with a visible warning', async () => {
  const a = await catalogApp('players.html', {
    'data/draft-applicants/index.json': () => new Response('', { status: 503 }),
  });
  try {
    await a.run('assets/js/player-workspace-v1.mjs');
    assert.ok(a.catalog.length >= 1842);
    assert.equal(a.d.querySelector('#resultCount b').textContent.replaceAll(',', ''), String(a.catalog.length));
    assert.equal(a.d.querySelector('#draftFilterStatus').hidden, false);
    assert.equal(a.d.querySelector('#draftSeason').disabled, true);
  } finally {
    a.close();
  }
});

test('the original eligibility board retains all target players and its independent filters', async () => {
  const a = await catalogApp('draft-hub.html');
  try {
    a.eval('assets/js/draft-hub-v1.js');
    await a.run('assets/js/draft-hub-v2.mjs');
    const master = JSON.parse(read('data/master/player_master_229_v2.json')),
      expected = master.filter(
        (p) =>
          Number(p.current_roster?.grade || p.volleyball?.grade || 0) === 4 ||
          p.current_roster?.draft_eligible ||
          p.volleyball?.draft_eligible,
      );
    assert.equal(a.d.querySelectorAll('#dhGrid .dh-card').length, expected.length);
    a.click('#daReferenceOpen');
    assert.equal(a.d.querySelector('#eligibilityReference').open, true);
    assert.match(a.d.querySelector('#dhGrid').textContent, /참고 대상/);
    a.change('#dhHeight', '195');
    assert.ok(
      [...a.d.querySelectorAll('#dhGrid .dh-meta')].every(
        (x) => Number(x.textContent.match(/키 ([\d.]+)/)[1]) >= 195,
      ),
    );
    assert.equal(a.d.querySelectorAll('#daResultBody .da-official-roster tbody tr').length, 59);
  } finally {
    a.close();
  }
});

test('closing a deep-linked application removes stale applicant state before changing gender', async () => {
  const r = rows.find((r) => r.gender === 'M'),
    a = await catalogApp('draft-hub.html?gender=M&applicant=' + r.applicant_id);
  try {
    await a.run('assets/js/draft-hub-v2.mjs');
    assert.ok(a.d.querySelector('#daDetailDialog').open);
    a.click('[data-close="daDetailDialog"]');
    assert.equal(new URL(a.w.location.href).searchParams.has('applicant'), false);
    a.click('[data-gender="W"]');
    assert.equal(a.d.querySelector('#daDetailDialog').open, false);
    assert.equal(new URL(a.w.location.href).searchParams.get('gender'), 'W');
  } finally {
    a.close();
  }
});
