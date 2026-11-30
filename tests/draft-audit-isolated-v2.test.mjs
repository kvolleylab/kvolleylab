import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import fs from 'node:fs/promises';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {installReadOnlyGuard, playwright, verifyObservedAssets} from '../scripts/quality_audit/draft_live_readonly_v2.mjs';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const repoURL = 'https://api.github.com/repos/kvolleylab/kvolleylab';
const contentPath = '/contents/data/drafts/2026-27/men.json';
const token = 'isolated-browser-fixture-token'; // Deliberately invalid outside the intercepted fixture.
const sha = value => createHash('sha256').update(value).digest('hex');

test('public UI evidence requires every deployed asset and exact local bytes', () => {
  const required=['page.html','module.mjs'], value=sha('same bytes');
  const complete=required.map(name=>({path:name,deployed_sha256:value,local_sha256:value}));
  assert.equal(verifyObservedAssets(complete,required).outcome,'PASS');
  assert.equal(verifyObservedAssets(complete.slice(0,1),required).outcome,'NOT VERIFIED');
  assert.equal(verifyObservedAssets([{...complete[0],deployed_sha256:sha('different')},complete[1]],required).outcome,'NOT VERIFIED');
  assert.equal(verifyObservedAssets([{path:required[0]},complete[1]],required).outcome,'NOT VERIFIED');
});

async function localServer() {
  let receivedWrites = 0;
  const types = {'.html': 'text/html', '.mjs': 'text/javascript', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json'};
  const server = http.createServer(async (req, res) => {
    if (!['GET', 'HEAD'].includes(req.method)) { receivedWrites++; res.writeHead(405).end(); return; }
    const rel = decodeURIComponent(new URL(req.url, 'http://localhost').pathname).slice(1);
    if (rel === 'guard-fixture') { res.writeHead(200, {'Content-Type':'text/html'}).end('<!doctype html><title>Isolated guard fixture</title>'); return; }
    const file = path.resolve(root, rel);
    if (!file.startsWith(root + path.sep) || rel.split('/').some(x => x.startsWith('.')) ||
        !(rel === 'v-league-draft.html' || /^(assets|data)\//.test(rel))) { res.writeHead(403).end(); return; }
    try { const bytes = await fs.readFile(file); res.writeHead(200, {'Content-Type':types[path.extname(file)] || 'application/octet-stream'}).end(req.method === 'HEAD' ? undefined : bytes); }
    catch { res.writeHead(404).end(); }
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  return {origin:`http://127.0.0.1:${server.address().port}`, receivedWrites:()=>receivedWrites,
    close:()=>new Promise(resolve => server.close(resolve))};
}

test('read-only browser guard prevents all mutation methods from reaching a server', async () => {
  const server = await localServer(), browser = await playwright().chromium.launch({headless:true});
  try {
    const context = await browser.newContext({serviceWorkers:'block'});
    const guard = await installReadOnlyGuard(context, {allowedOrigins:[server.origin]});
    const page = await context.newPage(); await page.goto(server.origin + '/guard-fixture');
    const rejected = await page.evaluate(async () => {
      const results=[];
      for (const method of ['POST','PUT','PATCH','DELETE']) {
        try { await fetch('/guard-fixture', {method, body:'synthetic'}); results.push(false); }
        catch { results.push(true); }
      }
      return results;
    });
    assert.deepEqual(rejected, [true,true,true,true]);
    assert.equal(server.receivedWrites(), 0);
    assert.equal(guard.blocked.filter(x=>x.reason==='NON_READ_METHOD').length, 4);
    assert.ok(guard.allowed_reads >= 1);
    await context.close();
  } finally { await browser.close(); await server.close(); }
});

test('exact draft page in Chromium saves only to a disk-backed GitHub fixture', async t => {
  const directory = await fs.mkdtemp(path.join(os.tmpdir(), 'kvl-draft-browser-fixture-'));
  const statePath = path.join(directory, 'state.json');
  await fs.copyFile(path.join(root, 'tests/fixtures/draft-board-empty-2026-27.json'), statePath);
  const server = await localServer(), browser = await playwright().chromium.launch({headless:true});
  const context = await browser.newContext({viewport:{width:1440,height:1000}, serviceWorkers:'block'});
  let mode='normal', putRequests=0, persistedWrites=0, apiIntercepts=0;
  const read = async () => JSON.parse(await fs.readFile(statePath, 'utf8'));
  const json = (route, value, status=200) => route.fulfill({status, contentType:'application/json', body:JSON.stringify(value)});
  await context.routeWebSocket('**', socket => socket.close());
  await context.route('**/*', async route => {
    const request=route.request(), url=new URL(request.url()), method=request.method();
    if (url.origin === 'https://api.github.com') {
      apiIntercepts++;
      const authenticated=request.headers().authorization === `Bearer ${token}`;
      if (method==='GET' && url.href==='https://api.github.com/user') return json(route, authenticated?{login:'isolated-browser-admin'}:{}, authenticated?200:401);
      if (method==='GET' && url.href===repoURL) return json(route,{permissions:{push:authenticated}});
      if (url.pathname === new URL(repoURL).pathname + contentPath) {
        const bytes=await fs.readFile(statePath);
        if (method==='GET') return json(route,{sha:sha(bytes),content:bytes.toString('base64')});
        if (method==='PUT') {
          putRequests++;
          if (!authenticated || mode==='forbidden') return json(route,{},403);
          const body=JSON.parse(request.postData());
          assert.equal(body.branch,'data/draft-board');
          if (mode==='conflict' || body.sha!==sha(bytes)) return json(route,{},409);
          const next=Buffer.from(body.content,'base64');
          assert.ok(!next.includes(Buffer.from(token)), 'Fixture token must not enter stored data');
          await fs.writeFile(statePath,next); persistedWrites++;
          if (mode==='lost-response') return route.abort('failed');
          return json(route,{content:{sha:sha(next)},commit:{sha:sha(next)}});
        }
      }
      return route.abort('blockedbyclient');
    }
    if (url.origin===server.origin && ['GET','HEAD'].includes(method)) return route.continue();
    // No external route is ever continued, including GitHub PUT and unknown hosts.
    return route.abort('blockedbyclient');
  });
  const page=await context.newPage();
  const open=async()=>{
    await page.goto(server.origin+'/v-league-draft.html?season=2026-27&gender=M');
    await page.waitForFunction(()=>document.querySelectorAll('[data-right]').length===28);
  };
  const submit=async()=>{
    await page.locator('#draftForm button[type="submit"]').click();
    await page.waitForFunction(()=>!document.querySelector('#editor').open || !document.querySelector('#formError').hidden);
  };
  const authenticate=async()=>{
    await page.locator('#adminOpen').click();
    await page.locator('#draftForm [name="token"]').fill(token); await submit();
    assert.equal(await page.locator('#editor').evaluate(x=>x.open),false);
    assert.equal(await page.locator('#adminBar').evaluate(x=>x.hidden),false);
  };
  const color=async name=>{
    await page.locator('[data-action="color"][data-target="SFB"]').click();
    await page.locator('#draftForm [name="unknown"]').uncheck();
    await page.locator('#draftForm [name="colorName"]').fill(name);
    await page.locator('#draftForm [name="reason"]').fill('격리된 Chromium 저장 경계 검증');
  };
  try {
    await open();
    await t.test('anonymous localStorage flag cannot activate editor or writes',async()=>{
      await page.evaluate(()=>localStorage.setItem('kvlAdminAccess','1'));
      assert.equal(await page.locator('#draftBoard .db-edit').count(),0);
      assert.equal(putRequests,0);
    });
    await t.test('fake authentication and actual form persist one revision and audited actor',async()=>{
      await authenticate(); await color('격리 검증 색상'); await submit();
      const state=await read(); assert.equal(state.revision,1); assert.equal(state.audit.length,1);
      assert.equal(state.audit[0].actor,'isolated-browser-admin');
      assert.equal(state.teams[0].color.name,'격리 검증 색상');
      assert.match(await page.locator('#saveStatus').textContent(),/저장 완료/);
    });
    await t.test('refresh reads persisted fixture and discards token authority',async()=>{
      await open(); assert.equal(await page.locator('#draftBoard .db-edit').count(),0);
      assert.match(await page.locator('#saveStatus').textContent(),/버전 1/);
      const storage=await page.evaluate(()=>JSON.stringify({local:{...localStorage},session:{...sessionStorage}}));
      assert.ok(!storage.includes(token)); assert.equal(await page.locator('input[name="token"]').count(),0);
    });
    for (const [failure,expected] of [['conflict','다른 관리자'],['forbidden','저장 권한']]) {
      await t.test(`${failure} retains input and does not persist or report success`,async()=>{
        mode='normal'; await open(); await authenticate(); const before=await read();
        mode=failure; await color('저장 금지 검증'); await submit();
        assert.equal(await page.locator('#editor').evaluate(x=>x.open),true);
        assert.ok((await page.locator('#formError').textContent()).includes(expected));
        assert.equal(await page.locator('#draftForm [name="colorName"]').inputValue(),'저장 금지 검증');
        assert.equal((await read()).revision,before.revision);
        assert.doesNotMatch(await page.locator('#saveStatus').textContent(),/저장 완료/);
      });
    }
    await t.test('lost response blocks blind retry; reload discovers exactly one committed fixture change',async()=>{
      mode='normal'; await open(); await authenticate(); const before=await read(), writes=persistedWrites;
      mode='lost-response'; await color('응답 유실 검증'); await submit(); const requests=putRequests;
      assert.equal(persistedWrites,writes+1); assert.equal((await read()).revision,before.revision+1);
      assert.doesNotMatch(await page.locator('#saveStatus').textContent(),/저장 완료/);
      await submit(); assert.equal(putRequests,requests);
      mode='normal'; await open();
      assert.match(await page.locator('#saveStatus').textContent(),new RegExp(`버전 ${before.revision+1}`));
      assert.equal(await page.locator('#draftBoard .db-edit').count(),0);
    });
    assert.equal(server.receivedWrites(),0);
    assert.ok(apiIntercepts > putRequests, 'Authentication and readback must also use the intercepted API');
    assert.equal(persistedWrites,2);
  } finally {
    await context.close(); await browser.close(); await server.close();
    await fs.rm(directory,{recursive:true,force:true});
  }
});
