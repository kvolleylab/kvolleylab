import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import {execFileSync} from 'node:child_process';
import {createRequire} from 'node:module';
import {joinApplicants} from '../assets/js/draft-applicants-core.mjs';
import {mergeResults} from '../assets/js/draft-history-v1.mjs';
const require=createRequire(import.meta.url),{JSDOM,VirtualConsole}=require(process.env.KVL_JSDOM_PATH||'jsdom');
const root=path.resolve(new URL('..',import.meta.url).pathname),base='8c4327c9669f2c251be16c8d0fe596168159bf6b';
const read=f=>fs.readFileSync(path.join(root,f),'utf8'),json=f=>JSON.parse(read(f));
const original=f=>execFileSync('git',['show',`${base}:${f}`],{cwd:root,encoding:'utf8',maxBuffer:8*1024*1024});
const approved=json('docs/validation/player-identity-20261024/approved.json').corrections,byId=new Map(approved.map(x=>[x.player_id,x]));
const expected={'KVL-P-000083':'옹민혁','KVL-P-000050':'염시원','KVL-P-000107':'전유석','KVL-P-000192':'장승호','KVL-P-000034':'송건환','KVL-P-001462':'이소민'};
async function app(source=read,scripts=read){
 const dom=new JSDOM(read('players.html'),{url:'https://kvolleylab.com/players.html',runScripts:'outside-only',virtualConsole:new VirtualConsole()}),w=dom.window;
 w.Blob=Blob;w.Response=Response;w.DecompressionStream=DecompressionStream;w.scrollTo=()=>{};w.HTMLElement.prototype.scrollIntoView=()=>{};
 w.HTMLDialogElement.prototype.showModal=function(){this.open=true};w.HTMLDialogElement.prototype.close=function(){this.open=false};
 w.fetch=async input=>{const f=new URL(typeof input==='string'?input:input.url,w.location.href).pathname.slice(1);try{return new Response(source(f),{status:200})}catch{return new Response('',{status:404})}};
 const files=scripts===original
  ? ['player-school-master-v2.js','player-school-master-compat-v2.js','player-search-v2.js']
  : ['player-school-master-v2.js','player-school-master-compat-v2.js','player-id-collision-quarantine-v1.js',
     'kvl-pro-current-master-v1.js','kvl-vleague-draft-bridge-v1.js','kvl-common-player-profile-v1.js',
     'kvl-vleague-profile-enrichment-v1.js','player-search-v2.js'];
 for(const f of files)w.eval(scripts('assets/js/'+f));
 const catalog=JSON.parse(JSON.stringify(await w.KVLPlayerCatalogReady)),modules=new Map();
 // A module query versions the URL, not the underlying file. Keep it in
 // the VM cache key. Use an anonymous session without contacting Supabase.
 async function module(f){
  if(modules.has(f))return modules.get(f);
  const file=f.split(/[?#]/,1)[0];
  const code=file==='assets/js/kvl-supabase-browser-v1.mjs'
   ? 'export const supabase={auth:{onAuthStateChange(){},getSession:async()=>({data:{session:null}})},functions:{invoke:async()=>({data:null,error:{message:"anonymous"}})}}'
   : read(file);
  const m=new vm.SourceTextModule(code,{context:dom.getInternalVMContext(),identifier:f});
  modules.set(f,m);
  await m.link((s,r)=>module(path.posix.normalize(path.posix.join(path.posix.dirname(r.identifier),s))));
  return m;
 }
 return {w,d:w.document,catalog,async run(f){await(await module(f)).evaluate()},close(){w.close()}};
}
test('six owner-reviewed names use the exact existing IDs and affiliations',()=>{
 assert.deepEqual(Object.fromEntries(approved.map(x=>[x.player_id,x.after])),expected);
 assert.deepEqual(approved.map(x=>x.school),['경일대학교','경희대학교','중부대학교','충남대학교','홍익대학교','광주여자대학교']);
 const old=JSON.parse(original('data/changelog/player_corrections_v1.json')),current=json('data/changelog/player_corrections_v1.json');
 assert.deepEqual(current.slice(0,old.length),old);assert.equal(current.length-old.length,6);
 for(const c of approved){const entry=current.find(x=>x.player_id===c.player_id&&x.changed_at==='2026-10-24');assert.equal(entry.before,c.before);assert.equal(entry.after,c.after);assert.equal(entry.review_status,'approved_by_project_owner');assert.equal(entry.source_urls.length,2)}
});
const universityNames=new Map([['KVL-P-000010',['박건빈','박경빈']],['KVL-P-000165',['신주우','신준우']]]);
test('active records retain every field except approved names and timestamps',()=>{
 for(const f of ['data/master/player_master.json','data/master/player_master_229_v2.json']){
  const before=JSON.parse(original(f)),after=json(f);assert.equal(after.length,before.length);
  for(let i=0;i<before.length;i++){const b=before[i],a=structuredClone(after[i]),c=byId.get(b.system.player_id);
   if(f.endsWith('229_v2.json')&&universityNames.has(b.system.player_id)){
    const [oldName,newName]=universityNames.get(b.system.player_id);
    for(const key of ['name_ko','name_native']){
     assert.equal(b.identity[key],oldName);assert.equal(a.identity[key],newName);a.identity[key]=oldName;
    }
   }
   if(b.system.player_id==='KVL-P-000009'){
    assert.equal(b.identity.birth_date,'2006-03-11');
    for(const key of ['name_ko','name_native']){
     assert.equal(b.identity[key],'이관우');assert.equal(a.identity[key],'여광우');
     a.identity[key]=b.identity[key];
    }
   }
   if(c){assert.equal(a.identity.name_ko,c.after);assert.equal(a.system.updated_at,'2026-10-24');a.identity.name_ko=b.identity.name_ko;if('name_native'in b.identity){assert.equal(a.identity.name_native,c.after);a.identity.name_native=b.identity.name_native}a.system.updated_at=b.system.updated_at}assert.deepEqual(a,b,`${f} ${i}`)}
 }
 for(const f of ['data/domestic/university-u-league-women-2026.json','data/domestic/university-danyang-women-2026.json']){
  const before=JSON.parse(original(f)),after=json(f);assert.equal(after.players.length,before.players.length);for(let i=0;i<before.players.length;i++){const b=before.players[i],a=after.players[i];if(b.id==='KVL-P-001462'){assert.equal(a.name,'이소민');a.name=b.name}}assert.deepEqual(after,before,f)
 }
 for(const f of ['data/competitions/university-league-men-2026/rosters.json','data/competitions/university-league-women-2026/rosters.json']){
  const before=JSON.parse(original(f)),after=json(f);
  // Restore only the four reviewed U-League strings before the full historical comparison.
  if(f==='data/competitions/university-league-men-2026/rosters.json'){
   for(const [team,id,number,oldName,newName] of [
    ['INHA','KVL-P-000010',6,'박건빈','박경빈'],
    ['CHOSUN','KVL-P-000165',15,'신주우','신준우'],
   ]){
    const matches=after[team].players.filter(p=>p.playerId===id);
    assert.equal(matches.length,1);
    const player=matches[0];
    assert.equal(player.number,number);
    for(const key of ['name','en']){
     assert.equal(player[key],newName);
     player[key]=oldName;
    }
   }
  }
  for(const [team,g] of Object.entries(before)){
   for(let i=0;i<(g.players||[]).length;i++){
    const b=g.players[i],a=after[team].players[i],c=byId.get(b.playerId);
    if(c){assert.equal(a.name,c.after);assert.equal(a.en,c.after);a.name=b.name;a.en=b.en}
   }
  }
  assert.deepEqual(after,before,f);
 }
});
test('only six reviewed applicant links change; original 99 links and remaining 12 holds are retained',()=>{
 const f='data/draft-applicants/2026-27/player-links.json',before=JSON.parse(original(f)),after=json(f),byApplicant=new Map(approved.map(c=>[c.applicant_id,c]));
 assert.equal(after.links.length,before.links.length);let changed=0;
 for(let i=0;i<before.links.length;i++){const b=before.links[i],a=after.links[i],c=byApplicant.get(b.applicant_id);if(!c){assert.deepEqual(a,b);continue}changed++;assert.notEqual(b.status,'matched');assert.equal(a.status,'matched');assert.equal(a.player_id,c.player_id);assert.equal(a.profile_verified,true);assert.ok(a.evidence.some(e=>e.rule==='name_birth_date'&&e.master_checked));assert.ok(a.evidence.some(e=>e.reviewer==='project_owner'))}
 assert.equal(changed,6);const linked=after.links.filter(x=>x.status==='matched');assert.equal(linked.length,105);assert.equal(new Set(linked.map(x=>x.player_id)).size,105);assert.equal(after.links.filter(x=>x.status!=='matched').length,12);
 assert.equal(read('data/draft-applicants/2026-27/applicants.json'),original('data/draft-applicants/2026-27/applicants.json'));
 // Final selections are a separate, sourced annual overlay; they no longer stay empty.
 const rows=joinApplicants(json('data/draft-applicants/2026-27/applicants.json'),after),snapshot=structuredClone(rows);
 const joined=mergeResults(rows,json('data/draft-applicants/2026-27/results.json'),'2026-27');
 assert.deepEqual(rows,snapshot);assert.equal(joined.length,117);assert.equal(joined.filter(r=>r.selection.status==='selected').length,34);
 for(let i=0;i<rows.length;i++){const {selection,application_status,application_update,...facts}=joined[i],{selection:oldSelection,application_status:oldStatus,...originalFacts}=rows[i];assert.deepEqual(facts,originalFacts);}
});
test('actual combined catalog changes six reviewed and two university names and preserves all 1842 IDs and other identity/history fields',async()=>{
 // Keep the historical 1,842-player source list and normalization identical
 // on both sides. The live workspace is exercised independently below.
 const historical=f=>f==='data/national/player_id_links_v1.json'?original(f):read(f);
 const b=await app(original,original),a=await app(historical,original);try{
  assert.equal(a.catalog.length,1842);assert.equal(new Set(a.catalog.map(p=>p.playerId)).size,1842);assert.equal(a.catalog.length,b.catalog.length);let changed=0;
  for(let i=0;i<b.catalog.length;i++){const old=b.catalog[i],now=structuredClone(a.catalog[i]),c=byId.get(old.playerId);if(c){assert.equal(old.nameKo,c.before);assert.equal(now.nameKo,c.after);assert.equal(now.school,c.school);now.nameKo=old.nameKo;changed++}
   if(universityNames.has(old.playerId)){
    const [before,after]=universityNames.get(old.playerId);
    assert.equal(old.nameKo,before);assert.equal(now.nameKo,after);now.nameKo=before;changed++;
   }
   assert.deepEqual(now,old,old.playerId)
  }
  assert.equal(changed,8);
 }finally{a.close();b.close()}
});
for(const historical of [true,false]){
 test((historical?'school snapshot':'current clubs and schools')+' retain six reviewed draft profile links',async()=>{
  const a=historical?await app(read,original):await app();
  try{
   await a.run('assets/js/player-workspace-v1.mjs');
   const change=(selector,value,type='change')=>{
    const e=a.d.querySelector(selector);
    e.value=value;
    assert.equal(e.value,value,selector);
    e.dispatchEvent(new a.w.Event(type,{bubbles:true}));
   };
   const clubs=new Map([['옹민혁','한국전력'],['전유석','우리카드']]);
   change('#draftSeason','2026-27');
   for(const c of approved){
    const team=!historical&&clubs.get(c.after);
    change('[name="level"]',team?'professional':'university');
    change('#schoolFilter',team||c.school);
    change('#playerSearch',c.after,'input');
    await new Promise(r=>setTimeout(r,220));
    assert.equal(a.d.querySelector('#resultCount').textContent,'검색 결과 1명',c.after);
    const profile=a.d.querySelector('[data-profile]');
    assert.equal(new URL(profile.href).searchParams.get('id'),c.player_id);
    assert.ok(profile.textContent.includes(c.after));
   }
  }finally{a.close()}
 });
}
test('unrelated namesakes, rejected candidate IDs and historical source snapshots are untouched',async()=>{
 const a=await app();try{
  for(const [id,name]of [['KVL-P-000188','김관응'],['KVL-P-000753','이소민'],['KVL-P-000049','이수민'],['KVL-P-000131','이수민']])assert.equal(a.catalog.find(x=>x.playerId===id)?.nameKo,name);
  const links=json('data/draft-applicants/2026-27/player-links.json').links;
  assert.ok(!approved.some(c=>['KVL-P-000188','KVL-P-000753'].includes(c.player_id)));
  for(const c of approved)assert.equal(links.find(x=>x.applicant_id===c.applicant_id).player_id,c.player_id);
  for(const f of ['data/master/player_master_229_v1.json','data/national/national_team_history_v1.json'])assert.equal(read(f),original(f));
 }finally{a.close()}
});

test('only the two approved birth dates and international timeline owners changed',()=>{
 const path='data/national/player_id_links_v1.json';
 const before=JSON.parse(original(path));
 for(const [id,name,old,dob] of [['KVL-P-001608','최민호','1988-04-28','1988-04-19'],
   ['KVL-P-001513','배준솔','2006-04-25','2006-04-24']]){
  const person=before.links.find(x=>x.player_id===id);
  assert.equal(person.name_ko,name);assert.equal(person.birth_date,old);
  person.birth_date=dob;
 }
 assert.deepEqual(json(path),before);
 const timeline='data/timeline/player_timeline_v1.json',rows=JSON.parse(original(timeline));
 const master=json('data/master/player_master_international_v1.json');
 const ids=new Map(master.map(p=>[p.system.legacy_player_id,p.system.player_id]));
 assert.equal(ids.size,221);
 let count=0;
 for(const row of rows){
  if(!ids.has(row.player_id))continue;
  assert.ok(row.events.every(e=>e.source_ids[0].startsWith('SRC-INT-VNL-')));
  assert.equal(ids.get(row.player_id),row.player_id.replace('KVL-P-','KVL-I-'));
  row.player_id=ids.get(row.player_id);count++;
 }
 assert.equal(count,221);
 assert.deepEqual(json(timeline),rows);
});
