import test from 'node:test';
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {endpoint} from '../supabase/functions/player-directory/handler.mjs';
import {mountDirectory} from '../assets/js/player-directory-v1.mjs';
import builder from '../scripts/player_directory.cjs';
import refresh from '../scripts/refresh_player_directory.cjs';
const {JSDOM}=createRequire(import.meta.url)(process.env.KVL_JSDOM_PATH || 'jsdom');
const id='KVL-P-000001',hidden='KVL-I-000003';
const login=async token=>token==='bad'?null:{id:'verified',is_anonymous:token==='guest'};
const call=(handler,body={},token='valid',origin='https://kvolleylab.com')=>handler(
  new Request('https://example.org',{method:'POST',headers:{origin,authorization:'Bearer '+token},body:JSON.stringify(body)}));
test('no session, invalid token, anonymous and disallowed origin never reach lookup',async()=>{
  let lookups=0;
  const handler=endpoint(login,()=>lookups++);
  for(const token of ['','bad','guest'])assert.equal((await call(handler,{},token)).status,401);
  assert.equal((await call(handler,{},'valid','https://example.org')).status,403);
  assert.equal(lookups,0);
});
test('reject client role, forged account, mixed modes, bulk and malformed filters',async()=>{
  const handler=endpoint(login,()=>null);
  for(const b of [{role:'admin'},{actor:id},{id,q:'x'},{id:[id]},{after:'1'},{q:'x'.repeat(61)},null,[],{scope:'vleague'}])
    assert.equal((await call(handler,b)).status,400);
});
test('account and scope are decided by the database and inaccessible IDs match missing ones',async()=>{
  const handler=endpoint(login,async(actor,target,q,after)=>{
    assert.equal(actor,'verified');
    return {players:target===id?[{id}]:[],more:false};
  });
  const r=await call(handler,{id});
  assert.equal(r.status,200);assert.match(r.headers.get('cache-control'),/no-store/);
  for(const target of [hidden,'KVL-P-999999'])assert.equal((await call(handler,{id:target})).status,404);
  assert.equal((await call(endpoint(login,()=>null))).status,403);
  const outage=await call(endpoint(login,()=>{throw Error('private')}));
  assert.equal(outage.status,503);assert.doesNotMatch(await outage.text(),/private/);
});
test('paging cursor points to the last visible record',async()=>{
  const r=await call(endpoint(login,()=>({players:[{id}],more:true})),{q:'팀'});
  assert.equal((await r.json()).next,id);
});
const ready=()=>new Promise(resolve=>setImmediate(resolve));
for(const width of [360,1180])test('search, profile, back, no public fallback, logout clears delayed response '+width,async()=>{
  const win=new JSDOM('<main></main>').window;
  Object.defineProperty(win,'innerWidth',{value:width});
  const root=win.document.querySelector('main');
  let notify,finish,fail=false;
  const response={data:{players:[{id,name:'<b>가</b>',team:'대학',position:'S',jersey:'6'}]}};
  const close=mountDirectory(root,{auth:{onAuthStateChange(cb){
    notify=cb;return {data:{subscription:{unsubscribe(){}}}};
  }},functions:{invoke:async(name,{body})=>{
    assert.equal(name,'player-directory');
    if(fail)throw Error();
    return body.q==='pending'?new Promise(resolve=>{finish=resolve}):response;
  }}});
  const search=async q=>{root.querySelector('input').value=q;root.querySelector('form').requestSubmit();await ready()};
  await search('가');assert.equal(root.querySelector('b'),null);
  root.querySelector('section button').click();await ready();assert.match(root.textContent,/#6/);
  root.querySelector('section button').click();await ready();assert.ok(!root.querySelector('h2'));
  fail=true;await search('가');assert.doesNotMatch(root.textContent,/대학/);assert.match(root.textContent,/조회할 수/);
  fail=false;await search('pending');notify('SIGNED_OUT');finish(response);await ready();
  assert.doesNotMatch(root.textContent,/대학/);close();win.close();
});
test('reviewed catalog, active profiles and league foreign players keep league scope',async()=>{
  const source=await builder.catalog(),records=builder.directory(source);
  assert.deepEqual(builder.summary(records),{domestic:1534,vleague:292,international:221});
  const expected=JSON.parse(readFileSync('data/kovo/official-notices/2026-27/roster_projection.json')).active_players.length;
  assert.ok(expected>0);
  assert.equal(source.rows.length,expected);
  const active=new Set(source.rows.map(r=>r.playerId));
  assert.equal(records.filter(p=>active.has(p.id)&&p.scope==='vleague').length,expected);
  assert.equal(records.filter(p=>active.has(p.id)&&p.nationality&&p.nationality!=='KOR').length,27);
  assert.ok(records.every(p=>!('birthDate' in p||'sourceIds' in p||'salary' in p)));
  assert.throws(()=>refresh.plan(source,'0/0/0/0'));
  const plan=refresh.plan(source,`1534/292/221/${expected}`);
  assert.equal(plan.split('\n').filter(l=>l.startsWith('"KVL-')).length,2047);
  assert.throws(()=>builder.directory({...source,international:[]}));
  assert.throws(()=>builder.directory({...source,players:source.players.concat(source.players[0])}));
  const intl=source.players.find(p=>p.playerId.startsWith('KVL-I-'));
  intl.level='professional';assert.throws(()=>builder.directory(source));
});
