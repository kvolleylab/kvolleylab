import test from 'node:test';
import './draft-storage-review.test.mjs';
import {observeOperator} from '../scripts/quality_audit/draft_admin_observer_v2.mjs';
const gitBlob = bytes => createHash('sha1').update('blob '+bytes.length+'\0').update(bytes).digest('hex');
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import fs from 'node:fs/promises';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {allowedPublicFont, decodePublicModel, inspectPublicDraft, installReadOnlyGuard, observePublicFonts, observePublicModels, playwright, verifyObservedAssets, verifyPublicRepresentation, verifyPublicResources} from '../scripts/quality_audit/draft_live_readonly_v2.mjs';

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
    assert.equal(guard.non_read_attempts, 4);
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
        if (method==='GET') return json(route,{sha:gitBlob(bytes),content:bytes.toString('base64')});
        if (method==='PUT') {
          putRequests++;
          if (!authenticated || mode==='forbidden') return json(route,{},403);
          const body=JSON.parse(request.postData());
          assert.equal(body.branch,'data/draft-board');
          if (mode==='conflict' || body.sha!==gitBlob(bytes)) return json(route,{},409);
          const next=Buffer.from(body.content,'base64');
          assert.ok(!next.includes(Buffer.from(token)), 'Fixture token must not enter stored data');
          await fs.writeFile(statePath,next); persistedWrites++;
          if (mode==='lost-response') return route.abort('failed');
          return json(route,{content:{sha:gitBlob(next)},commit:{sha:sha(next).slice(0,40)}});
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
      const finish=observeOperator(page);
      await authenticate(); await color('격리 검증 색상'); await submit();
      const state=await read(); assert.equal(state.revision,1); assert.equal(state.audit.length,1);
      assert.equal(state.audit[0].actor,'isolated-browser-admin');
      assert.equal(state.teams[0].color.name,'격리 검증 색상');
      assert.match(await page.locator('#saveStatus').textContent(),/저장 완료/);
      await page.locator('#refresh').click();
      await page.waitForFunction(()=>document.querySelector('#saveStatus').textContent.startsWith('최신 저장 확인'));
      const observation=await finish();
      assert.equal(observation.origin,server.origin);
      assert.equal(observation.actorMatched,true);
      assert.equal(observation.authRevision,0);
      assert.equal(observation.readRevision,1);
      assert.equal(observation.readBlob,gitBlob(await fs.readFile(statePath)));
      for (const value of [token,'isolated-browser-admin','격리 검증 색상','경계 검증']) {
        assert.equal(JSON.stringify(observation).includes(value),false);
      }
    });
    await t.test('refresh reads persisted fixture and discards token authority',async()=>{
      await open(); assert.equal(await page.locator('#draftBoard .db-edit').count(),0);
      assert.match(await page.locator('#saveStatus').textContent(),/버전 1/);
      const storage=await page.evaluate(()=>JSON.stringify({local:{...localStorage},session:{...sessionStorage}}));
      assert.ok(!storage.includes(token)); assert.equal(await page.locator('input[name="token"]').count(),0);
    });
    for (const [failure,expected] of [['conflict','다른 관리자'],['forbidden','저장 권한']]) {
      await t.test(`${failure} retains input and does not persist or report success`,async()=>{
        mode='normal'; await open(); const finish=observeOperator(page); await authenticate(); const before=await read();
        mode=failure; await color('저장 금지 검증'); await submit();
        assert.equal(await page.locator('#editor').evaluate(x=>x.open),true);
        assert.ok((await page.locator('#formError').textContent()).includes(expected));
        assert.equal(await page.locator('#draftForm [name="colorName"]').inputValue(),'저장 금지 검증');
        await assert.rejects(finish(),/Incomplete draft observation/);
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


test('font exception permits only the observed Pretendard stylesheet and font GETs', () => {
  const base='https://cdn.jsdelivr.net/gh/orioncactus/pretendard/dist/web/static/';
  for (const file of ['pretendard.css','woff2/Pretendard-Regular.woff2','woff/Pretendard-Bold.woff']) {
    assert.equal(allowedPublicFont(new URL(base+file),'GET'),true);
    for (const method of ['HEAD','POST','PUT','PATCH','DELETE']) assert.equal(allowedPublicFont(new URL(base+file),method),false);
  }
  for (const url of [base+'other.js',base+'pretendard.css?other=1',base+'../../other.css',base.replace('https:','http:')+'pretendard.css',base.replace('https://','https://synthetic@')+'pretendard.css',base.replace('cdn.jsdelivr.net','untrusted.example')+'pretendard.css']) {
    assert.equal(allowedPublicFont(new URL(url),'GET'),false);
  }
});

test('observed public source requires matching branch, division and exact Git blob bytes', async () => {
  const bytes=await fs.readFile(path.join(root,'data/drafts/2026-27/men.json'));
  const blobSHA=createHash('sha1').update(`blob ${bytes.length}\0`).update(bytes).digest('hex');
  const record={sha:blobSHA,content:bytes.toString('base64')};
  const opts={kind:'runtime',gender:'M',sourcePath:'data/drafts/2026-27/men.json',ref:'data/draft-board'};
  const result=decodePublicModel(Buffer.from(JSON.stringify(record)),opts);
  assert.equal(result.evidence.model_sha256,sha(bytes)); assert.equal(result.evidence.git_blob_sha,blobSHA);
  assert.equal(result.model.picks.length,28);
  assert.throws(()=>decodePublicModel(Buffer.from(JSON.stringify({...record,sha:'0'.repeat(40)})),opts),/content identity/);
  assert.throws(()=>decodePublicModel(Buffer.from(JSON.stringify(record)),{...opts,ref:'main'}),/source branch/);
  assert.throws(()=>decodePublicModel(Buffer.from(JSON.stringify(record)),{...opts,gender:'W'}),/source path/);
});

test('public audit matches completed and ongoing models without granting editor authority', async t => {
  const server=await localServer(), browser=await playwright().chromium.launch({headless:true});
  const seed=async gender=>JSON.parse(await fs.readFile(path.join(root,`data/drafts/2026-27/${gender==='M'?'men':'women'}.json`),'utf8'));
  try {
    for (const gender of ['M','W']) for (const ongoing of [false,true]) {
      await t.test(`${gender} ${ongoing?'ongoing fourth round remains visible':'completed fourth round hides only seven passes'}`,async()=>{
        const model=await seed(gender), before=JSON.stringify(model);
        if (ongoing) {
          model.event.status='selecting';
          model.picks.find(x=>x.round===4).result={status:'waiting',actual_team:null,player:null};
        }
        const bytes=Buffer.from(JSON.stringify(model));
        const blobSHA=createHash('sha1').update(`blob ${bytes.length}\0`).update(bytes).digest('hex');
        const context=await browser.newContext({viewport:{width:gender==='W'?390:1440,height:1000},serviceWorkers:'block'});
        await context.routeWebSocket('**',socket=>socket.close());
        await context.route('**/*',async route=>{
          const request=route.request(),url=new URL(request.url());
          if (request.method()==='GET' && url.origin==='https://api.github.com' &&
              url.pathname===`/repos/kvolleylab/kvolleylab/contents/data/drafts/2026-27/${gender==='M'?'men':'women'}.json` && url.searchParams.get('ref')==='data/draft-board') {
            return route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({sha:blobSHA,content:bytes.toString('base64')})});
          }
          if (url.origin===server.origin && ['GET','HEAD'].includes(request.method())) return route.continue();
          return route.abort('blockedbyclient');
        });
        try {
          const page=await context.newPage(), models=observePublicModels(page,{siteOrigin:server.origin});
          await page.goto(`${server.origin}/v-league-draft.html?season=2026-27&gender=${gender}`);
          const result=await inspectPublicDraft(page,gender,models);
          assert.equal(result.source.model_sha256,sha(bytes));
          assert.equal(result.source.git_blob_sha,blobSHA);
          assert.equal(result.representation.original_rights,28);
          assert.equal(result.representation.fourth_round_hidden,!ongoing);
          assert.equal(result.representation.visible_rights,ongoing?28:21);
          if (gender==='W') assert.ok(result.actions.includes('trade-detail'),'Women public trade detail must remain usable');
          assert.throws(()=>verifyPublicRepresentation(model,{...result,right_ids:result.right_ids.slice(1)}),/Visible rights/);
          assert.throws(()=>verifyPublicRepresentation(model,{...result,right_ids:[...result.right_ids,result.right_ids[0]]}),/Visible rights/);
          assert.throws(()=>verifyPublicRepresentation(model,{...result,actions:[...result.actions,'result']}),/mutation actions/);
          assert.throws(()=>verifyPublicRepresentation(model,{...result,admin_hidden:false}),/authenticated toolbar/);
          assert.throws(()=>verifyPublicRepresentation(model,{...result,unlabelled_edit_controls:1}),/unidentified editing/);
          await page.locator('#draftBoard').evaluate(el=>el.insertAdjacentHTML('beforeend','<button class="db-edit" data-action="result">Synthetic unauthorized edit</button>'));
          await assert.rejects(()=>inspectPublicDraft(page,gender,models),/mutation actions/);
          if (!ongoing) assert.equal(JSON.stringify(model),before,'Public inspection must not mutate the original model');
        } finally { await context.close(); }
      });
    }
    assert.equal(server.receivedWrites(),0);
  } finally { await browser.close(); await server.close(); }
});


test('observed packaged Pretendard prefix stays restricted to exact font assets and GET', () => {
  const base='https://cdn.jsdelivr.net/gh/orioncactus/pretendard/packages/pretendard/dist/web/static/';
  for (const weight of ['Thin','ExtraLight','Light','Regular','Medium','SemiBold','Bold','ExtraBold','Black']) {
    for (const extension of ['woff','woff2']) {
      const url=new URL(`${base}${extension}/Pretendard-${weight}.${extension}`);
      assert.equal(allowedPublicFont(url,'GET'),true);
      for (const method of ['HEAD','POST','PUT','PATCH','DELETE']) assert.equal(allowedPublicFont(url,method),false);
    }
  }
  assert.equal(allowedPublicFont(new URL(base+'pretendard.css'),'GET'),true);
  for (const suffix of ['woff2/Pretendard-Regular.woff','woff/Pretendard-Regular.woff2','woff2/Pretendard-Regular.woff2.js',
    'woff2/Pretendard-Regular.woff2?token=synthetic','woff2/Other-Regular.woff2','woff2/Pretendard-Regular.woff2/extra',
    'woff2/%2e%2e/other.js','woff2/%2fPretendard-Regular.woff2','other.css','../static-evil/pretendard.css']) {
    assert.equal(allowedPublicFont(new URL(base+suffix),'GET'),false,suffix);
  }
  for (const url of [base.replace('packages/pretendard/','packages/other/')+'pretendard.css',
    base.replace('https:','http:')+'pretendard.css',base.replace('cdn.jsdelivr.net','cdn.jsdelivr.net.evil.example')+'pretendard.css',
    base.replace('https://','https://synthetic:credential@')+'pretendard.css']) {
    assert.equal(allowedPublicFont(new URL(url),'GET'),false);
  }
});

test('blocked reads, trackers, WebSockets and failed or missing fonts cannot produce public UI PASS', () => {
  const guard={non_read_attempts:0,blocked_count:0,websockets_blocked:0};
  const face={family:'Pretendard',weight:'400',style:'normal',status:'loaded'};
  const fonts={primary_family:'Pretendard',font_set_status:'loaded',faces:[face],requested_weights:['400'],checks:[{weight:'400',outcome:'PASS',faces:[face]}]};
  assert.equal(verifyPublicResources(guard,fonts).outcome,'PASS');
  assert.equal(verifyPublicResources({...guard,blocked_count:12},fonts).outcome,'NOT VERIFIED');
  assert.equal(verifyPublicResources({...guard,blocked_count:1,blocked:[{reason:'ORIGIN_NOT_ALLOWED',path:'/tracker'}]},fonts).outcome,'NOT VERIFIED');
  assert.equal(verifyPublicResources({...guard,websockets_blocked:1},fonts).outcome,'NOT VERIFIED');
  assert.equal(verifyPublicResources({...guard,non_read_attempts:1,blocked_count:1},fonts).outcome,'FAIL');
  assert.equal(verifyPublicResources(null,fonts).outcome,'NOT VERIFIED');
  for (const change of [null,{...fonts,faces:[]},{...fonts,primary_family:'Arial'},
    {...fonts,faces:[{...face,status:'error'}]}, {...fonts,faces:[{...face,status:'loading'}]},
    {...fonts,checks:null}, {...fonts,requested_weights:['400','700']},
    {...fonts,checks:[{weight:'400',outcome:'NOT VERIFIED',faces:[]}]},
    {...fonts,checks:[{weight:'400',outcome:'PASS',faces:[]}]},
    {...fonts,checks:[{weight:'400',outcome:'PASS',faces:[{...face,status:'error'}]}]},
    {...fonts,checks:[{weight:'400',outcome:'PASS',faces:[{...face,family:'Arial'}]}]}]) {
    assert.equal(verifyPublicResources(guard,change).outcome,'NOT VERIFIED');
  }
});

test('Chromium font evidence rejects silent fallback even when the document font set is loaded', async () => {
  const browser=await playwright().chromium.launch({headless:true});
  const context=await browser.newContext({serviceWorkers:'block'});
  try {
    const page=await context.newPage();
    await page.setContent('<div id="draftBoard" style="font-family:Pretendard,Arial,sans-serif;font-weight:400">KVL</div>');
    const guard={non_read_attempts:0,blocked_count:0,websockets_blocked:0};
    const absent=await observePublicFonts(page);
    assert.equal(absent.font_set_status,'loaded');
    assert.equal(verifyPublicResources(guard,absent).outcome,'NOT VERIFIED');
    await page.evaluate(async()=>{
      const face=new FontFace('Pretendard','url(data:font/woff2;base64,AAAA)',{weight:'400'});
      document.fonts.add(face); await face.load().catch(()=>{});
    });
    const failed=await observePublicFonts(page);
    assert.equal(failed.font_set_status,'loaded');
    assert.ok(failed.faces.some(face=>face.status==='error'));
    assert.equal(verifyPublicResources(guard,failed).outcome,'NOT VERIFIED');
    // A local font alias tests the FontFace observation path only; it is not deployed Pretendard evidence.
    await page.evaluate(async()=>{
      document.fonts.clear();
      const face=new FontFace('Pretendard','local("Arial"), local("Liberation Sans"), local("DejaVu Sans")',{weight:'400'});
      document.fonts.add(face); await face.load();
    });
    const loaded=await observePublicFonts(page);
    assert.equal(verifyPublicResources(guard,loaded).outcome,'PASS');
    assert.deepEqual(loaded.requested_weights,['400']);
    assert.equal(loaded.checks[0].faces[0].status,'loaded');
  } finally { await context.close(); await browser.close(); }
});
