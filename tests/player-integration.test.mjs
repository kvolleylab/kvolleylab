import {createHash} from 'node:crypto';import test from 'node:test';import assert from 'node:assert/strict';import fs from 'node:fs';import path from 'node:path';import vm from 'node:vm';import {execFileSync} from 'node:child_process';import {createRequire} from 'node:module';
import {mergeResults,validateAgainstCatalog} from '../assets/js/draft-history-v1.mjs';
import {joinApplicants} from '../assets/js/draft-applicants-core.mjs';
import {isDeepStrictEqual} from 'node:util';
const require=createRequire(import.meta.url),{JSDOM,VirtualConsole}=require(process.env.KVL_JSDOM_PATH||'jsdom'),root=path.resolve(new URL('..',import.meta.url).pathname),read=p=>fs.readFileSync(path.join(root,p),'utf8'),base='7f5b90109c912ee1cdaa93c463a5d667a1a95bdb';
const {deepStrictEqualBounded}=require('../scripts/quality_audit/bounded_assert.cjs');
const {IDENTITY_RELEASE,PRO_RELEASE,snapshotReader,moduleLoader}=require('./player-audit-fixtures.cjs');
const reviewed=snapshotReader(root,IDENTITY_RELEASE),professional=snapshotReader(root,PRO_RELEASE);
const original=p=>execFileSync('git',['show',`${base}:${p}`],{cwd:root,encoding:'utf8'}),data=JSON.parse(read('data/draft-applicants/2026-27/applicants.json')),mapping=JSON.parse(read('data/draft-applicants/2026-27/player-links.json')),rows=joinApplicants(data,mapping);
function assertApprovedSourceDelta(file,previous){
 const current=JSON.parse(read(file)),before=JSON.parse(previous(file));
 const plan=JSON.parse(read('config/quality-audit/player-corrections-v2.json'));
 const restored=structuredClone(current);let ids=0,names=0;
 for(const p of restored){
  const id=plan.id_corrections.find(r=>r.source===file&&r.new_id===p.system.player_id);
  if(id){assert.equal(p.system.legacy_player_id,id.old_id);assert.equal(p.identity.name_ko,id.name);p.system.player_id=id.old_id;delete p.system.legacy_player_id;ids++;}
  const name=plan.name_corrections.find(r=>r.source===file&&r.id===p.system.player_id);
  if(name){assert.equal(p.identity.name_ko,name.after);assert.equal(p.identity.birth_date,name.dob);p.identity.name_ko=name.before;
   const old=before.find(x=>x.system.player_id===name.id);if(old.identity.name_native===name.before){assert.equal(p.identity.name_native,name.after);p.identity.name_native=name.before;}names++;}
 }
 assert.equal(ids,file.includes('_pro_')?32:0);assert.equal(names,file.includes('_229_')?3:0);
 assert.ok(isDeepStrictEqual(restored,before),'Only the 32 reviewed IDs / 3 names and legacy identity metadata may differ; every other historical field must match');
}
function setup(html,url='players.html',overrides={},source=read){const errors=[],requestAudit=[],vc=new VirtualConsole();vc.on('jsdomError',e=>{if(!e.message.includes('navigation'))errors.push(e.message)});vc.on('error',(...e)=>errors.push(e.map(String).join(' ')));const dom=new JSDOM(html,{url:'https://kvolleylab.com/'+url,runScripts:'outside-only',pretendToBeVisual:true,virtualConsole:vc}),w=dom.window;Object.defineProperty(w,'crypto',{value:require('node:crypto').webcrypto});w.Blob=Blob;w.Response=Response;w.Headers=Headers;w.Request=Request;w.TextEncoder=TextEncoder;w.TextDecoder=TextDecoder;w.DecompressionStream=DecompressionStream;w.scrollTo=()=>{};w.HTMLElement.prototype.scrollIntoView=function(){};w.HTMLDialogElement.prototype.showModal=function(){this.open=true};w.HTMLDialogElement.prototype.close=function(){this.open=false;this.dispatchEvent(new w.Event('close'))};w.fetch=async (input,init={})=>{const u=new URL(typeof input==='string'?input:input.url,w.location.href),file=u.pathname.replace(/^\//,'');if(u.origin!==w.location.origin){let action='other';try{const value=JSON.parse(init.body||'{}').action;if(['list_bookmarks','list_notes','toggle_bookmark','save_note','delete_note'].includes(value))action=value}catch{}requestAudit.push({origin:u.origin,method:init.method||'GET',action});return new Response('{"message":"Offline unauthenticated test"}',{status:401,headers:{'Content-Type':'application/json'}})}if(file in overrides)return overrides[file]();try{return new Response(source(file),{status:200})}catch{return new Response('',{status:404})}};
 const run=moduleLoader(source,dom.getInternalVMContext());
 return {dom,w,d:w.document,errors,requestAudit,run,eval(file){w.eval(source(file))},close(){w.close()},change(selector,value){const el=w.document.querySelector(selector);el.value=value;el.dispatchEvent(new w.Event('change',{bubbles:true}))},click(selector){w.document.querySelector(selector).click()}};
}
async function catalogApp(url='players.html',overrides={},source=read){
 const a=setup(source(url.split('?')[0]),url,overrides,source);
 for(const file of [...(source===read?['player-source-corrections-v2.js']:[]),'player-school-master-v2.js','player-school-master-compat-v2.js',
   ...(source===read?['player-id-collision-quarantine-v1.js','kvl-vleague-draft-bridge-v1.js','kvl-common-player-profile-v1.js','kvl-vleague-profile-enrichment-v1.js']:[]),
   'player-search-v2.js'])a.eval('assets/js/'+file);
 a.catalog=await a.w.KVLPlayerCatalogReady;return a;
}
let catalog;
test('current catalog preserves a national-only reviewed DOB in the registered professional profile',async()=>{
 const id='KVL-P-001527',national=JSON.parse(read('data/national/player_id_links_v1.json')).links.find(p=>p.player_id===id);
 const a=await catalogApp();
 try{
  const player=a.catalog.find(p=>p.playerId===id);
  assert.equal(player.level,'professional');
  assert.ok(player.birthDate===national.birth_date,'existing reviewed DOB must survive without exposing it in diagnostics');
  assert.ok(player.sourceIds.includes('KVL-NATIONAL-PLAYER-ID-LINK'));
  assert.equal(a.catalog.filter(p=>p.playerId===id).length,1);
 }finally{a.close()}
});
test('missing reviewed identity proof keeps the existing national catalog identity',async()=>{
 const id='KVL-P-001527',national=JSON.parse(read('data/national/player_id_links_v1.json')).links.find(p=>p.player_id===id);
 const a=await catalogApp('players.html',{'data/draft-applicants/2026-27/player-links.json':()=>new Response('',{status:404})});
 try{
  const player=a.catalog.find(p=>p.playerId===id);
  assert.equal(player.level,'national');
  assert.ok(player.birthDate===national.birth_date);
  assert.equal(a.catalog.filter(p=>p.playerId===id).length,1);
 }finally{a.close()}
});
test('actual detail loader preserves reviewed DOB and falls back safely when applicant proof is unavailable',async()=>{
 const id='KVL-P-001527',national=JSON.parse(read('data/national/player_id_links_v1.json')).links.find(p=>p.player_id===id);
 for(const available of [true,false]){
  const overrides=available?{}:{'data/draft-applicants/2026-27/applicants.json':()=>new Response('',{status:404})};
  const a=setup(read('player.html'),'player.html?id='+id,overrides);
  try{
   for(const file of ['player-source-corrections-v2.js','player-school-master-v2.js','player-school-master-compat-v2.js','player-id-collision-quarantine-v1.js','kvl-vleague-draft-bridge-v1.js','player-detail-v2.js'])a.eval('assets/js/'+file);
   for(let n=0;n<200&&!a.d.querySelector('.pd-title');n++)await new Promise(resolve=>setTimeout(resolve,5));
   assert.equal(a.w.KVL_PROFILE_CONTEXT?.level,available?'professional':'national');
   const dob=[...a.d.querySelectorAll('.pd-info-item')].find(item=>item.querySelector('span')?.textContent==='생년월일')?.querySelector('strong')?.textContent;
   assert.ok(dob===national.birth_date,'detail must render the same reviewed DOB');
   assert.equal(a.requestAudit.filter(r=>r.method!=='GET').length,0);
  }finally{a.close()}
 }
});
test('offline module loader preserves cache-key URLs without treating queries as filenames',async()=>{
 const files={'entry.mjs':"import {n as a} from './value.mjs?v=1';import {n as b} from './value.mjs?v=2';export const values=[a,b];",
  'value.mjs':'export const n=++globalThis.executions;'},reads=[];
 const run=moduleLoader(file=>{reads.push(file);assert.ok(file in files);return files[file]},vm.createContext({executions:0}));
 assert.deepEqual(Array.from((await run('entry.mjs')).values),[1,2]);
 assert.deepEqual(Array.from((await run('entry.mjs?again=1')).values),[1,2]);
 assert.equal(reads.filter(f=>f==='value.mjs').length,2);
 assert.ok(reads.every(f=>!f.includes('?')));
 await assert.rejects(run('https://external.invalid/module.mjs'),/External module/);
 await assert.rejects(run('/%2e%2e%2foutside.mjs'),/Unsafe module path/);
});

test('current catalog extends the reviewed catalog only through approved professional sources and confirmed names',async()=>{
 const old=await catalogApp('players.html',{},reviewed),current=await catalogApp();
 try{
  const proPath='data/master/player_master_pro_vleague_2026_27_v1.json';
  assertApprovedSourceDelta(proPath,professional);
  const pro=await require('../assets/js/player-source-corrections-v2.js').project(proPath,JSON.parse(read(proPath))),proIds=new Set(pro.map(p=>p.system.player_id));
  assert.equal(proIds.size,pro.length);
  const expectedIds=new Set([...old.catalog.map(p=>p.playerId),...proIds]);
  const actualIds=current.catalog.map(p=>p.playerId);
  assert.equal(new Set(actualIds).size,actualIds.length);
  assert.deepEqual([...actualIds].sort(),[...expectedIds].sort(),'no missing legacy IDs or invented additional IDs');
  const byId=new Map(current.catalog.map(p=>[p.playerId,p]));
  for(const p of pro){
   const row=byId.get(p.system.player_id);
   assert.equal(row.level,'professional');assert.equal(row.nameKo,p.identity.name_ko);
   if(p.identity.birth_date)assert.equal(row.birthDate,p.identity.birth_date);
   assert.equal(row.gender,p.identity.gender);
   assert.equal(row.clubTeam,p.current_roster.team_name);
  }
  for(const file of ['data/master/player_master_229_v2.json','data/master/player_master_school_v1.json',
   'data/master/player_master_international_v1.json','data/domestic/university-u-league-women-2026.json',
   'data/domestic/university-danyang-women-2026.json','data/national/player_id_links_v1.json']){
   if(file==='data/master/player_master_229_v2.json')assertApprovedSourceDelta(file,reviewed);
   else assert.ok(read(file)===reviewed(file),`${file}: approved historical source is immutable`);
  }
  // Preserve the complete raw school comparison; accept only the owner's
  // three identified names and the explicitly confirmed Han OH correction.
  assert.equal(JSON.parse(execFileSync('python3',['-B','scripts/apply_school_corrections_v1.py','--check'],{cwd:root,encoding:'utf8'})).status,'PASS');
  const schoolNames=[
   {id:'KVL-P-000415',before:'왕한울',after:'왕한율',dob:'2010-01-04',position:'MB'},
   {id:'KVL-P-001305',before:'응승현',after:'옹승현',dob:'2010-04-10',position:'OH'},
   {id:'KVL-P-001317',before:'한승헌',after:'한송현',dob:'2010-01-15',position:'OH'},
  ];
  const identityChanges=[],names=[...require('../assets/js/player-source-corrections-v2.js').registry.name_corrections,...schoolNames];
  for(const row of old.catalog){
   if(proIds.has(row.playerId))continue; // Professional overlays are independently checked above.
   const now={...byId.get(row.playerId)},correction=names.find(r=>r.id===row.playerId);
   if(correction){assert.equal(now.nameKo,correction.after);assert.equal(now.birthDate,correction.dob);
    if(correction.position){assert.equal(row.nameKo,correction.before);assert.equal(now.position,correction.position);}
    now.nameKo=row.nameKo;}
   for(const field of ['nameKo','birthDate','gender'])if(now[field]!==row[field])identityChanges.push(`${row.playerId}:${field}`);
  }
  assert.equal(identityChanges.length,0,'Legacy identity fields lost: '+identityChanges.join(', '));
 }finally{old.close();current.close()}
});

test('historical approved data bridge preserves all 1842 IDs and the original renderer after reviewed name corrections',async()=>{const a=setup(original('players.html'),'players.html',{},reviewed),b=await catalogApp('players.html',{},reviewed);try{a.eval('assets/js/player-school-master-v2.js');a.eval('assets/js/player-school-master-compat-v2.js');a.w.eval(original('assets/js/player-search-v2.js').replace('players=[...master,...nationalFallback];','players=[...master,...nationalFallback];window.__catalog=players;'));for(let n=0;n<100&&!a.w.__catalog;n++)await new Promise(r=>setTimeout(r,5));catalog=JSON.parse(JSON.stringify(b.catalog));const normalized=catalog.map(({sourceIds,sourceRef,rosterHistory,...p})=>p);deepStrictEqualBounded(normalized,JSON.parse(JSON.stringify(a.w.__catalog)),'Legacy catalog differs; strict comparison scope unchanged');assert.equal(catalog.length,1842);assert.equal(new Set(catalog.map(p=>p.playerId)).size,1842);assert.equal(a.d.querySelectorAll('.ps-card-link').length,1842);assert.equal(validateAgainstCatalog(rows,catalog).filter(r=>r.player_id).length,105);assert.equal(JSON.parse(reviewed('docs/validation/player-identity-20261024/catalog-comparison.json')).changed_ids,0)}finally{a.close();b.close()}});
function inhaSelection(source){
 const selected=JSON.parse(reviewed('data/master/player_master_229_v2.json'))
  .filter(p=>p.current_roster?.school_name==='인하대학교'&&[3,4].includes(p.current_roster.grade))
  .map(p=>p.system.player_id);
 assert.equal(selected.length,7,'retain the original seven-player historical assertion');
 if(source===reviewed)return selected;
 const bridge=JSON.parse(read('data/kovo/official-notices/2026-27/draft_registration_bridge.json'));
 const promoted=new Set();
 for(const registration of bridge.registered.filter(r=>selected.includes(r.player_id))){
  const gender=registration.gender==='M'?'men':'women';
  const roster=JSON.parse(read(`data/competitions/v-league-${gender}-2026-27/rosters.json`))[registration.team_code];
  if(roster.players.some(p=>p.name===registration.name&&Number(p.number)===registration.number&&p.registrationSource===registration.registration_source_url))promoted.add(registration.player_id);
 }
 return selected.filter(id=>!promoted.has(id));
}
const visibleProfileIds=a=>[...a.d.querySelectorAll('.player-card a[data-profile]')].map(x=>x.dataset.profile).sort();
test('current unauthenticated workspace rejects demo accounts and never writes private notes or bookmarks',async()=>{
 for(const page of ['players.html','draft-hub.html']){
  const a=await catalogApp(page+'?mode=a');
  try{
   const sentinel=JSON.stringify({state:{accounts:{a:{notes:[{memo:'PRIVATE_TEST_SENTINEL'}]}}},who:'a'});
   a.w.sessionStorage.setItem('kvl-player-prototype-session-v1',sentinel);
   await a.run(page==='players.html'?'assets/js/player-workspace-v1.mjs':'assets/js/draft-hub-v2.mjs');
   assert.doesNotMatch(a.d.body.textContent,/PRIVATE_TEST_SENTINEL|회원 A|회원 B/);
   assert.equal(a.w.sessionStorage.getItem('kvl-player-prototype-session-v1'),sentinel);
   assert.equal(a.d.querySelectorAll('[data-account]').length,0);
   if(page==='draft-hub.html')a.click('[data-layout="cards"]');
   a.click(page==='players.html'?'[data-save-player]':'[data-save]');
   assert.ok(a.d.querySelector(page==='players.html'?'#accountDialog':'#daAccountDialog').open);
   if(page==='players.html'){
    a.click('[data-note-player]');assert.equal(a.d.querySelector('#memberNoteDialog').open,false);
    a.d.querySelector('#memberNoteForm').dispatchEvent(new a.w.Event('submit',{bubbles:true,cancelable:true}));
   }
   assert.ok(a.requestAudit.every(r=>['list_bookmarks','list_notes'].includes(r.action)),
    'Unauthenticated actions must not issue private write requests');
  }finally{a.close()}
 }
});
test('school and multiple grades combine; card/grid preserve filters across reviewed professional promotions',async()=>{
 for(const source of [reviewed,read]){
  const a=await catalogApp('players.html',{},source),expected=inhaSelection(source).sort();
  try{
   await a.run('assets/js/player-workspace-v1.mjs');a.change('[name="level"]','university');a.change('#schoolFilter','인하대학교');
   for(const g of ['3','4']){const x=a.d.querySelector(`[name="grade"][value="${g}"]`);x.checked=true;x.dispatchEvent(new a.w.Event('change',{bubbles:true}))}
   assert.equal(Number(a.d.querySelector('#resultCount b').textContent),expected.length);
   assert.deepEqual(visibleProfileIds(a),expected);
   assert.match(a.d.querySelector('[data-profile]').href,/school%3D|school=/);assert.ok(a.d.querySelector('[data-compare-id]'));
   a.click('[data-layout="compact"]');assert.equal(a.d.querySelectorAll('.player-tile').length,expected.length);
   assert.deepEqual(visibleProfileIds(a),expected);assert.equal(a.d.querySelector('.tile-school').textContent,'인하대학교');
   assert.equal(a.d.querySelectorAll('[name="grade"]:checked').length,2);
   a.change('[name="level"]','high_school');assert.equal(a.d.querySelector('#schoolFilter').value,'');assert.ok(a.d.querySelector('[name="grade"][value="4"]').disabled);
  }finally{a.close()}
 }
});
test('draft filter is the exact verified, nonwithdrawn link intersection; general search retains other players',async()=>{
 const a=await catalogApp();try{
  const linked=rows.filter(r=>r.player_id);assert.equal(linked.length,105);
  const updates=JSON.parse(read('data/draft-applicants/2026-27/results.json')).application_updates;
  assert.equal(updates.length,1);
  for(const u of updates){assert.equal(u.application_status,'withdrawn');assert.equal(u.record_status,'VERIFIED');assert.equal(u.access_level,'PUBLIC');assert.equal(u.source_id,'YNA-AKR20261028081651007');assert.equal(u.source_url,'https://www.yna.co.kr/amp/view/AKR20261028081651007');assert.ok(u.verified_at)}
  const withdrawn=new Set(updates.map(u=>u.applicant_id));
  const active=linked.filter(r=>!withdrawn.has(r.applicant_id));
  await a.run('assets/js/player-workspace-v1.mjs');a.change('#draftSeason','2026-27');
  assert.equal(Number(a.d.querySelector('#resultCount b').textContent),active.length);
  a.click('[data-layout="compact"]');while(!a.d.querySelector('#loadMore').hidden)a.click('#loadMore');
  assert.deepEqual(visibleProfileIds(a),active.map(r=>r.player_id).sort());
  a.change('[name="gender"]','M');assert.equal(Number(a.d.querySelector('#resultCount b').textContent),53);
  assert.ok(a.d.querySelector('#draftFilterStatus a'));a.change('#draftSeason','');assert.ok(Number(a.d.querySelector('#resultCount b').textContent.replaceAll(',',''))>53);
 }finally{a.close()}
});
test('URL restores school, multiple grades and layout; historical iframe and current shared modal retain canonical routes',async()=>{
 for(const source of [reviewed,read]){
  const a=await catalogApp('players.html?level=university&gender=M&school='+encodeURIComponent('인하대학교')+'&grade=3&grade=4&layout=compact',{},source),expected=inhaSelection(source).sort();
  try{
   await a.run('assets/js/player-workspace-v1.mjs');assert.deepEqual(visibleProfileIds(a),expected);a.click('[data-profile]');assert.ok(a.d.querySelector('#profileDialog').open);
   if(source===reviewed){const frame=a.d.querySelector('.profile-frame');assert.match(frame.src,/player.html\?id=KVL-P-/);assert.match(frame.src,/embed=1/)}
   else{const link=a.d.querySelector('.kvl-cpp-full-link');assert.match(link.href,/player.html\?id=KVL-P-/);assert.equal(new URL(link.href).searchParams.get('id'),expected[0]);assert.ok(a.d.querySelector('.kvl-cpp-name'))}
   a.click('[data-close="profileDialog"]');assert.equal(a.d.querySelector('#profileDialog').open,false);assert.deepEqual(visibleProfileIds(a),expected);
  }finally{a.close()}
 }
});
test('historical pre-member release denies simulated accounts and all note writes without modifying demo data',async()=>{for(const page of ['players.html','draft-hub.html']){const a=await catalogApp(page+'?mode=a',{},reviewed);try{const sentinel=JSON.stringify({state:{accounts:{a:{notes:[{memo:'PRIVATE_TEST_SENTINEL'}]}}},who:'a'});a.w.sessionStorage.setItem('kvl-player-prototype-session-v1',sentinel);await a.run(page==='players.html'?'assets/js/player-workspace-v1.mjs':'assets/js/draft-hub-v2.mjs');assert.doesNotMatch(a.d.body.textContent,/PRIVATE_TEST_SENTINEL|회원 A|회원 B/);assert.equal(a.w.sessionStorage.getItem('kvl-player-prototype-session-v1'),sentinel);assert.equal(a.d.querySelectorAll('textarea,[data-account]').length,0);a.click(page==='players.html'?'[data-member-unavailable]':'[data-save]');assert.ok(a.d.querySelector(page==='players.html'?'#accountDialog':'#daAccountDialog').open);assert.match(a.d.body.textContent,/준비 중/)}finally{a.close()}}});
test('unified hub has 59 men and 58 women, three modes and no links for all 12 pending records',async()=>{const a=await catalogApp('draft-hub.html?layout=cards');try{await a.run('assets/js/draft-hub-v2.mjs');assert.equal(a.d.querySelectorAll('.da-player-card').length,59);a.click('[data-layout="compact"]');assert.equal(a.d.querySelectorAll('.da-compact-grid article').length,59);a.click('[data-layout="table"]');assert.equal(a.d.querySelectorAll('tbody tr').length,59);a.change('[name="match_status"]','needs_review');assert.equal(a.d.querySelectorAll('tbody tr').length,1);assert.equal(a.d.querySelectorAll('tbody a[href*="player.html"]').length,0);a.click('tbody [data-detail]');assert.equal(a.d.querySelectorAll('#daDetailContent a[href*="player.html"]').length,0);a.click('[data-close="daDetailDialog"]');a.click('[data-gender="W"]');assert.equal(a.d.querySelectorAll('tbody tr').length,58);assert.equal(a.d.body.dataset.gender,'W');a.change('[name="match_status"]','unmatched');assert.equal(a.d.querySelectorAll('tbody tr').length,6);assert.equal(a.d.querySelectorAll('tbody a[href*="player.html"]').length,0)}finally{a.close()}});
test('hub filters include university underclassmen, high-school and industrial entries',async()=>{const a=await catalogApp('draft-hub.html?layout=table');try{await a.run('assets/js/draft-hub-v2.mjs');for(const [category,count] of [['high_school',5],['industrial',6],['university',48]]){a.change('[name="category"]',category);assert.equal(a.d.querySelectorAll('tbody tr').length,count)}for(const g of ['2','3']){a.d.querySelector(`[name="grade"][value="${g}"]`).checked=true}a.change('[name="category"]','university');assert.equal(a.d.querySelectorAll('tbody tr').length,18)}finally{a.close()}});
test('profile adds independent history and safe return without deleting timeline sections',async()=>{const row=rows.find(r=>r.player_id),a=setup(read('player.html'),'player.html?id='+row.player_id+'&return='+encodeURIComponent('draft-hub.html?season=2026-27&gender=M'));try{a.eval('assets/js/player-school-master-v2.js');a.eval('assets/js/player-school-master-compat-v2.js');a.eval('assets/js/player-detail-v2.js');a.eval('assets/js/player-canonical-identity-v1.js');for(let n=0;n<100&&!a.d.querySelector('.pd-title');n++)await new Promise(r=>setTimeout(r,5));const before=a.d.querySelector('#playerArea').innerHTML;await a.run('assets/js/player-profile-integration-v1.mjs');assert.ok(a.d.querySelector('#playerArea').innerHTML.startsWith(before));assert.match(a.d.querySelector('#playerDraftHistory').textContent,/공식 참가 신청 확인/);assert.match(a.d.querySelector('.pd-draft-title').href,/draft-hub.html\?season=2026-27/);assert.match(a.d.querySelector('.pd-back').href,/draft-hub/);assert.equal(a.d.querySelectorAll('textarea').length,0)}finally{a.close()}});
test('external return URLs are rejected',async()=>{const a=setup(read('player.html'),'player.html?id=KVL-P-000001&return=https://evil.example');try{await a.run('assets/js/player-profile-integration-v1.mjs');assert.equal(new URL(a.d.querySelector('.pd-back').href).origin,'https://kvolleylab.com')}finally{a.close()}});
test('selection facts are separate; future result joins preserve application and affiliation',()=>{const original=structuredClone(rows),r=rows[0],result={season:r.season,results:[{applicant_id:r.applicant_id,season:r.season,status:'selected',team:'TEST_TEAM',round:1,pick:1,access_level:'PUBLIC',record_status:'VERIFIED',source_url:'https://example.org/official-test',verified_at:'2099-01-01'}]};const joined=mergeResults(rows,result,r.season);assert.equal(joined[0].affiliation,r.affiliation);assert.equal(joined[0].application_status,'confirmed');assert.equal(joined[0].selection.status,'selected');assert.deepEqual(rows,original);assert.throws(()=>mergeResults(rows,{...result,results:[result.results[0],result.results[0]]},r.season));assert.throws(()=>mergeResults(rows,{...result,results:[{...result.results[0],record_status:'DRAFT'}]},r.season))});
test('changed catalog identity fails closed without changing permanent IDs',()=>{const r=rows.find(r=>r.player_id),catalog=[{playerId:r.player_id,nameKo:'다른 이름',gender:r.gender}];const checked=validateAgainstCatalog([r],catalog);assert.equal(checked[0].player_id,null);assert.equal(checked[0].match_status,'needs_review');assert.ok(r.player_id);assert.equal(validateAgainstCatalog([r],[{playerId:r.player_id,nameKo:r.name,gender:r.gender,birthDate:''}])[0].player_id,null)});
test('historical identity release changed no files outside the six reviewed identities and explicit link changes',()=>{const before=JSON.parse(read('docs/validation/player-identity-20261024/before.json')),allowed=new Set([...JSON.parse(read('docs/validation/player-identity-20261024/public-field-changes.json')).map(x=>x.file),'data/changelog/player_corrections_v1.json','data/draft-applicants/2026-27/player-links.json','docs/KVL_DECISION_LOG.md','README.md','docs/CHANGELOG.md','docs/ROADMAP.md','docs/PROJECT_BOARD.md']);for(const [file,hash] of Object.entries(before.files)){if(allowed.has(file))continue;assert.equal(createHash('sha256').update(reviewed.bytes(file)).digest('hex'),hash,file)}assert.ok(Object.keys(before.files).filter(p=>p.startsWith('data/')).length>200)});

test('draft source failure preserves general search with a visible warning',async()=>{const a=await catalogApp('players.html',{'data/draft-applicants/index.json':()=>new Response('',{status:503})});try{await a.run('assets/js/player-workspace-v1.mjs');assert.equal(Number(a.d.querySelector('#resultCount b').textContent.replaceAll(',','')),a.catalog.length);assert.equal(a.d.querySelector('#draftFilterStatus').hidden,false);assert.equal(a.d.querySelector('#draftSeason').disabled,true)}finally{a.close()}});

test('the original eligibility board retains all target players and its independent filters',async()=>{const a=await catalogApp('draft-hub.html');try{a.eval('assets/js/draft-hub-v1.js');await a.run('assets/js/draft-hub-v2.mjs');await a.w.KVLDraftEligibilityReady;const master=JSON.parse(read('data/master/player_master_229_v2.json')),expected=master.filter(p=>Number(p.current_roster?.grade||p.volleyball?.grade||0)===4||p.current_roster?.draft_eligible||p.volleyball?.draft_eligible);assert.equal(a.d.querySelectorAll('#dhGrid .dh-card').length,expected.length);a.click('#daReferenceOpen');assert.equal(a.d.querySelector('#eligibilityReference').open,true);assert.match(a.d.querySelector('#dhGrid').textContent,/참고 대상/);a.change('#dhHeight','195');assert.ok([...a.d.querySelectorAll('#dhGrid .dh-meta')].every(x=>Number(x.textContent.match(/키 ([\d.]+)/)[1])>=195));assert.equal(a.d.querySelectorAll('#daResultBody tbody tr').length,59)}finally{a.close()}});

test('closing a deep-linked application removes stale applicant state before changing gender',async()=>{const r=rows.find(r=>r.gender==='M'),a=await catalogApp('draft-hub.html?gender=M&applicant='+r.applicant_id);try{await a.run('assets/js/draft-hub-v2.mjs');assert.ok(a.d.querySelector('#daDetailDialog').open);a.click('[data-close="daDetailDialog"]');assert.equal(new URL(a.w.location.href).searchParams.has('applicant'),false);a.click('[data-gender="W"]');assert.equal(a.d.querySelector('#daDetailDialog').open,false);assert.equal(new URL(a.w.location.href).searchParams.get('gender'),'W')}finally{a.close()}});
