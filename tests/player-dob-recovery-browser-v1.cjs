'use strict';

/* Read-only Chromium acceptance on routed local repository files.
 * No live website/API reads, private writes, screenshots, source names or DOBs
 * in evidence. Phase codes: 1 players dialog, 2 player detail, 3 team profile,
 * 4 ambiguous choice, 5 professional context, 6 national context.
 */
const fs=require('node:fs');
const path=require('node:path');
const {gunzipSync}=require('node:zlib');
const {chromium}=require(process.env.KVL_PLAYWRIGHT_PATH||'playwright');

const ROOT=path.resolve(__dirname,'..');
const corrections=require('../assets/js/player-source-corrections-v2.js');
const BASE='https://kvolleylab.com';
const TARGET='KVL-P-001527',COLLISION='KVL-P-001620';
const REPORT=path.join(process.env.RUNNER_TEMP||'/tmp','kvl-player-dob-recovery-browser-report.json');
const MIME={'.html':'text/html','.css':'text/css','.js':'application/javascript',
 '.mjs':'application/javascript','.json':'application/json','.svg':'image/svg+xml',
 '.png':'image/png','.webp':'image/webp','.jpg':'image/jpeg','.jpeg':'image/jpeg',
 '.ico':'image/x-icon','.woff':'font/woff','.woff2':'font/woff2','.b64':'text/plain'};
const record={schema_version:1,passed:false,local_fixture:true,read_only:true,
 target_id:TARGET,collision_id:COLLISION,expected_view_count:63,completed_view_count:0,
 widths:[1440,390,360],views:[],network:{local_gets:0,external_aborted:0,
 non_get_aborted:0,beacon_aborted:0,websocket_aborted:0,path_aborted:0,local_missing:0,route_errors:0},
 private_read_calls:0,private_writes_blocked:0,page_error_count:0,failure_count:0};
let phase=0,width=0;
const schoolFilesByPage=new WeakMap();
const CONFIRMED_SCHOOL=[
 {id:'KVL-P-000415',name:'왕한율',dob:'2010-01-04',position:'MB',level:'middle_school'},
 {id:'KVL-P-001305',name:'옹승현',dob:'2010-04-10',position:'OH',level:'high_school'},
 {id:'KVL-P-001317',name:'한송현',dob:'2010-01-15',position:'OH',level:'high_school'},
];

class Failure extends Error{constructor(code){super('Browser acceptance failed');this.code=code}}
function requireTrue(value,code){if(!value)throw new Failure(code)}
function save(){
 fs.mkdirSync(path.dirname(REPORT),{recursive:true});
 const temporary=REPORT+'.tmp';
 fs.writeFileSync(temporary,JSON.stringify(record,null,2)+'\n');
 fs.renameSync(temporary,REPORT);
}
function json(relative){return JSON.parse(fs.readFileSync(path.join(ROOT,relative),'utf8'))}
function one(rows,predicate){const matches=rows.filter(predicate);requireTrue(matches.length===1,101);return matches[0]}
function validDate(value){
 if(typeof value!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(value))return false;
 const date=new Date(value+'T00:00:00Z');
 return Number.isFinite(date.getTime())&&date.toISOString().slice(0,10)===value;
}
function expectations(){
 const national=json('data/national/player_id_links_v1.json').links;
 const pro=json('data/master/player_master_pro_vleague_2026_27_v1.json');
 const park=one(pro,p=>p.system?.player_id==='KVL-P-001843');
 requireTrue(park.system.legacy_player_id==='KVL-P-001646'&&park.identity.name_ko==='박상우'&&park.identity.birth_date==='',215);
 const registration=json('data/kovo/official-notices/2026-27/draft_registration_bridge.json').registered;
 const target=one(national,p=>p.player_id===TARGET);
 const linked=one(registration,p=>p.player_id===TARGET);
 const collisionNational=one(national,p=>p.player_id===COLLISION);
 const collisionPro=one(pro,p=>p.system?.player_id===corrections.proId(COLLISION)&&p.system?.legacy_player_id===COLLISION).identity;
 requireTrue(validDate(target.birth_date)&&validDate(collisionNational.birth_date)&&validDate(collisionPro.birth_date),102);
 requireTrue(target.name_ko===linked.name&&linked.team_code==='OKF'&&linked.gender==='M',103);
 requireTrue(collisionNational.name_ko!==collisionPro.name_ko||collisionNational.birth_date!==collisionPro.birth_date,104);
 const ids=new Set(),add=id=>{requireTrue(typeof id==='string'&&!!id,105);ids.add(id)};
 for(const file of ['data/master/player_master_229_v2.json','data/master/player_master_pro_vleague_2026_27_v1.json']){
  for(const player of json(file))add(file.includes('_pro_')?corrections.proId(player.system.player_id):player.system.player_id);
 }
 const school=json('data/master/school_v2/meta.json');
 requireTrue(Array.isArray(school.files)&&school.files.length>0,105);
 const compressed=school.files.map(file=>{
  requireTrue(typeof file==='string'&&/^data\/master\/school_v2\/compact_\d+\.b64$/.test(file),105);
  return fs.readFileSync(path.join(ROOT,file),'utf8');
 }).join('');
 const schoolRows=JSON.parse(gunzipSync(Buffer.from(compressed,'base64')).toString('utf8'));
 requireTrue(Array.isArray(schoolRows)&&schoolRows.length===school.count,105);
 for(const row of schoolRows)add(row[0]);
 for(const player of json('data/master/player_master_international_v1.json')){
  const old=String(player.system?.player_id||''),suffix=old.match(/(\d+)$/);
  add(suffix?'KVL-I-'+suffix[1].padStart(6,'0'):'KVL-I-'+old.replace(/[^A-Za-z0-9_-]/g,''));
 }
 for(const file of ['data/domestic/university-u-league-women-2026.json','data/domestic/university-danyang-women-2026.json']){
  for(const player of json(file).players)add(player.id);
 }
 for(const player of national)add(player.player_id);
 return {catalogIds:[...ids].sort(),schoolFileCount:school.files.length,
  target:{id:TARGET,name:target.name_ko,dob:target.birth_date},
  professional:{id:corrections.proId(COLLISION),name:collisionPro.name_ko,dob:collisionPro.birth_date},
  national:{id:COLLISION,name:collisionNational.name_ko,dob:collisionNational.birth_date}};
}

// Deliberately no storage and no writer implementation. Unexpected calls fail
// locally; all real HTTP methods other than GET are blocked independently.
const READ_ONLY_SUPABASE=`
const user={id:'qa-read-only-user'};
const stats=globalThis.__KVL_DOB_QA_PRIVATE_STATS={reads:0,blocked:0};
const ok=(extra={})=>({data:{ok:true,...extra},error:null});
export function createClient(){return {
 auth:{
  getSession:async()=>({data:{session:{user,access_token:'qa-read-only'}},error:null}),
  getUser:async()=>({data:{user},error:null}),
  onAuthStateChange:()=>({data:{subscription:{unsubscribe(){}}}}),
  signOut:async()=>({error:null})
 },
 functions:{invoke:async(name,{body}={})=>{
  if(name==='member-access'&&body?.action==='status'){
   stats.reads++;return ok({access:true,role:'admin',account_status:'active'});
  }
  if(name==='admin-player-workspace'&&['status','list_notes','list_bookmarks'].includes(body?.action)){
   stats.reads++;return ok({items:[],bookmark_count:0,note_count:0});
  }
  stats.blocked++;
  return {data:{ok:false,error:'qa_read_only'},error:null};
 }}
}};
`;

async function intercept(context){
 await context.route('**/*',async route=>{
  const request=route.request();
  try{
   if(request.method()!=='GET'){record.network.non_get_aborted++;return await route.abort()}
   const url=new URL(request.url());
   if(url.origin!==BASE){record.network.external_aborted++;return await route.abort()}
   if(url.pathname==='/assets/vendor/supabase-js-2.84.0.mjs'){
    record.network.local_gets++;
    return await route.fulfill({status:200,contentType:'application/javascript',body:READ_ONLY_SUPABASE});
   }
   if(url.pathname==='/assets/js/member-access-gate-v1.mjs'){
    record.network.local_gets++;
    return await route.fulfill({status:200,contentType:'application/javascript',body:'// Local read-only fixture gate.'});
   }
   const decoded=decodeURIComponent(url.pathname),target=path.resolve(ROOT,'.'+decoded);
   if(!target.startsWith(ROOT+path.sep)||decoded.split('/').some(part=>part.startsWith('.'))||!MIME[path.extname(target)]){
    record.network.path_aborted++;return await route.abort();
   }
   let real;
   try{real=fs.realpathSync(target)}catch{record.network.local_missing++;return await route.fulfill({status:404,body:''})}
   if(!real.startsWith(ROOT+path.sep)){record.network.path_aborted++;return await route.abort()}
   record.network.local_gets++;
   if(path.extname(real)==='.b64'){
    const page=request.frame().page(),files=schoolFilesByPage.get(page)||new Set();
    files.add(real);schoolFilesByPage.set(page,files);
   }
   return await route.fulfill({status:200,contentType:MIME[path.extname(real)]||MIME[path.extname(target)],body:fs.readFileSync(real)});
  }catch{
   record.network.route_errors++;
   await route.abort().catch(()=>{});
  }
 });
 if(typeof context.routeWebSocket==='function')await context.routeWebSocket('**/*',socket=>{
  record.network.websocket_aborted++;socket.close();
 });
 await context.addInitScript(()=>{
  // Block WebSockets even on Playwright versions without routeWebSocket.
  globalThis.__KVL_DOB_QA_BLOCKED_SOCKETS=0;
  globalThis.__KVL_DOB_QA_BLOCKED_BEACONS=0;
  globalThis.WebSocket=class{constructor(){globalThis.__KVL_DOB_QA_BLOCKED_SOCKETS++;throw new Error('qa_socket_blocked')}};
  navigator.sendBeacon=()=>{globalThis.__KVL_DOB_QA_BLOCKED_BEACONS++;return false};
 });
}

async function fits(page){
 const result=await page.evaluate(()=>({width:innerWidth,scroll:document.documentElement.scrollWidth}));
 requireTrue(result.scroll<=result.width+2,201);
 return {viewport_width:result.width,document_width:result.scroll,within_viewport:true};
}
async function catalogEvidence(page,expected,catalogIds){
 const result=await page.evaluate(async ({wanted,expectedIds})=>{
  const catalog=await window.KVLPlayerCatalogReady;
  const rows=Array.isArray(catalog)?catalog.filter(p=>p.playerId===wanted.id):[];
  const ids=Array.isArray(catalog)?catalog.map(p=>p.playerId).sort():[];
  return {catalog_count:Array.isArray(catalog)?catalog.length:0,target_count:rows.length,
   expected_catalog_count:expectedIds.length,
   catalog_ids_match:ids.length===expectedIds.length&&ids.every((id,index)=>id===expectedIds[index]),
   catalog_unique_count:Array.isArray(catalog)?new Set(catalog.map(p=>p.playerId)).size:0,
   catalog_dob_preserved:rows.length===1&&rows[0].birthDate===wanted.dob,
   catalog_identity_preserved:rows.length===1&&rows[0].nameKo===wanted.name};
 },{wanted:expected,expectedIds:catalogIds});
 return {...result,school_source_file_count:schoolFilesByPage.get(page)?.size||0};
}
async function commonProfileEvidence(page,selector,expected){
 await page.locator(selector).waitFor({state:'visible',timeout:20000});
 await page.waitForFunction(({selector,id,dob})=>{
  const panel=document.querySelector(selector);
  if(!panel)return false;
  const idMatches=!!panel.querySelector('[data-kvl-cpp-id="'+id+'"]')||
   [...panel.querySelectorAll('.kvl-cpp-full-link')].some(a=>new URL(a.href).searchParams.get('id')===id);
  if(!idMatches)return false;
  const field=[...panel.querySelectorAll('.kvl-cpp-summary .kvl-cpp-facts>div')]
   .find(row=>row.querySelector('dt')?.textContent.trim()==='생년월일');
  return field?.querySelector('dd')?.textContent.trim()===dob;
 },{selector,id:expected.id,dob:expected.dob},{timeout:20000});
 return page.locator(selector).evaluate((panel,wanted)=>{
  const summary=panel.querySelector('.kvl-cpp-summary');
  const field=[...summary.querySelectorAll('.kvl-cpp-facts>div')]
   .find(row=>row.querySelector('dt')?.textContent.trim()==='생년월일');
  const idMatches=!!panel.querySelector('[data-kvl-cpp-id="'+wanted.id+'"]')||
   [...panel.querySelectorAll('.kvl-cpp-full-link')].some(a=>new URL(a.href).searchParams.get('id')===wanted.id);
  return {profile_id_matches:idMatches,
   name_matches:summary.querySelector('.kvl-cpp-name h3')?.textContent.trim()===wanted.name,
   dob_preserved:field?.querySelector('dd')?.textContent.trim()===wanted.dob,
   position_preserved:!wanted.position||[...summary.querySelectorAll('.kvl-cpp-facts>div')]
    .find(row=>row.querySelector('dt')?.textContent.trim()==='포지션')?.querySelector('dd')?.textContent.trim()===wanted.position,
   nested_frame_count:panel.querySelectorAll('iframe').length};
 },expected);
}
async function detailEvidence(page,expected,scope=''){
 await page.locator('#playerArea .pd-title').waitFor({state:'visible',timeout:20000});
 return page.locator('#playerArea').evaluate((area,{wanted,scope})=>{
  const field=[...area.querySelectorAll('.pd-info-item')]
   .find(row=>row.querySelector('span')?.textContent.trim()==='생년월일');
  const context=window.KVL_PROFILE_CONTEXT;
  return {profile_id_matches:context?.id===wanted.id,
   name_matches:area.querySelector('.pd-title')?.textContent.trim()===wanted.name,
   dob_preserved:field?.querySelector('strong')?.textContent.trim()===wanted.dob,
   scope_matches:scope?context?.scope===scope:context?.level===(wanted.level||'professional'),
   position_preserved:!wanted.position||area.querySelector('.pd-position-item strong')?.textContent.trim()===wanted.position,
   ambiguous_choice_absent:!area.querySelector('.pd-identity-choice'),
   private_or_compare_controls:area.querySelectorAll('[data-compare-id],[data-save-player],[data-cpp-bookmark],[data-cpp-note-editor]').length};
 },{wanted:expected,scope});
}
function verifyIdentity(result){
 requireTrue(result.profile_id_matches&&result.name_matches&&result.dob_preserved,202);
 if('position_preserved'in result)requireTrue(result.position_preserved,213);
 if('scope_matches'in result)requireTrue(result.scope_matches&&result.ambiguous_choice_absent,203);
 if('nested_frame_count'in result)requireTrue(result.nested_frame_count===0,204);
}

async function view(context,number,id,fn){
 phase=number;
 const page=await context.newPage();
 let errors=0;
 page.setDefaultTimeout(20000);
 page.on('pageerror',()=>{errors++});
 try{
  const evidence=await fn(page);
  const metrics=await fits(page);
  requireTrue(errors===0,205);
  record.views.push({phase:number,id,width,...metrics,...evidence,passed:true});
  record.completed_view_count=record.views.length;
  save();
 }finally{
  const stats=await page.evaluate(()=>({reads:globalThis.__KVL_DOB_QA_PRIVATE_STATS?.reads||0,
   blocked:globalThis.__KVL_DOB_QA_PRIVATE_STATS?.blocked||0,
   beacons:globalThis.__KVL_DOB_QA_BLOCKED_BEACONS||0,
   sockets:globalThis.__KVL_DOB_QA_BLOCKED_SOCKETS||0})).catch(()=>({reads:0,blocked:0,beacons:0,sockets:0}));
  record.private_read_calls+=stats.reads;record.private_writes_blocked+=stats.blocked;
  record.network.websocket_aborted+=stats.sockets;record.page_error_count+=errors;
  record.network.beacon_aborted+=stats.beacons;
  await page.close();
 }
}

async function verifyArchiveLinks(context){
 const page=await context.newPage();
 const source='data/vnl/v25_argentina_belgium.json';
 const fixture=JSON.stringify([
  {country:'Argentina',name:'Test Player',entryStatus:'Active',player_id:'archive-1'},
  {country:'Argentina',entryStatus:'Reserve',player_id:'archive-2'},
  {country:'Argentina',name:'Test Pending',player_id:'archive-3'}
 ]);
 const digest=require('node:crypto').createHash('sha256').update(fixture).digest('hex');
 let requests=0,manifestRequests=0;
 page.on('pageerror',()=>{record.page_error_count++});
 try{
  await page.route(BASE+'/'+source,route=>{requests++;return route.fulfill({contentType:'application/json',body:fixture})});
  await page.route(BASE+'/data/master/player_link_index_v1.json',route=>route.fulfill({json:{testplayer:{player_id:'different-player'}}}));
  await page.route(BASE+'/data/entries/vnl-2026-men-v25-status.json',route=>{manifestRequests++;return route.fulfill({json:{teams:{}}})});
  for(const mode of ['pending','mismatch','reviewed']){
   const proof={access_level:'PUBLIC',record_status:'VERIFIED',verified_at:'fixture',source_ids:['fixture'],sha256:mode==='reviewed'?digest:'0'.repeat(64)};
   const manifestURL=BASE+'/scripts/quality_audit/public-review-manifest.json';
   await page.route(manifestURL,route=>route.fulfill({json:{files:mode==='pending'?{}:{[source]:proof}}}));
   await page.goto(BASE+'/argentina.html');
   if(mode==='reviewed'){
    await page.locator('#ntUnknownBody .nt-status.unknown').waitFor();
    await page.waitForTimeout(1350); // Include both legacy name-linker retries.
    const rows=page.locator('tr[data-profile-link="withheld"]');
    requireTrue(await rows.count()===3&&await rows.locator('a').count()===0,222);
    for(const group of ['Active','Reserve','Unknown']){
     requireTrue(await page.locator('#nt'+group+'Count').textContent()==='1명',223);
    }
    requireTrue(await page.locator('#ntReserveBody tr td').nth(1).textContent()==='',224);
   }else{
    await page.getByText('명단 공개 검수 중',{exact:true}).waitFor();
    requireTrue(await page.locator('tr[data-profile-link]').count()===0,225);
   }
   requireTrue(requests===({pending:0,mismatch:1,reviewed:2})[mode]&&manifestRequests===0,226);
   await page.unroute(manifestURL);
  }
 }finally{await page.close()}
}

async function main(){
 save();
 const expected=expectations();
 const browser=await chromium.launch({headless:true,args:[
  '--disable-background-networking','--disable-component-update','--disable-sync',
  '--host-resolver-rules=MAP * ~NOTFOUND','--no-first-run']});
 try{
  for(width of record.widths){
   const context=await browser.newContext({viewport:{width,height:width===1440?900:844},
    serviceWorkers:'block',deviceScaleFactor:1});
   try{
    await intercept(context);
    await verifyArchiveLinks(context);
    await view(context,1,TARGET,async page=>{
     await page.goto(BASE+'/players.html?id='+TARGET,{waitUntil:'domcontentloaded'});
     const result=await commonProfileEvidence(page,'#profileDialog[open]',expected.target);
     verifyIdentity(result);
     const catalog=await catalogEvidence(page,expected.target,expected.catalogIds);
     requireTrue(catalog.catalog_ids_match&&catalog.school_source_file_count===expected.schoolFileCount&&
      catalog.catalog_unique_count===catalog.catalog_count&&
      catalog.target_count===1&&catalog.catalog_dob_preserved&&catalog.catalog_identity_preserved,206);
     return {...result,...catalog};
    });
    await view(context,2,TARGET,async page=>{
     await page.goto(BASE+'/player.html?id='+TARGET,{waitUntil:'domcontentloaded'});
     const result=await detailEvidence(page,expected.target);verifyIdentity(result);return result;
    });
    await view(context,3,TARGET,async page=>{
     await page.goto(BASE+'/teams.html?category=pro&gender=men&league=vleague&season=2026-27&team=OKF',{waitUntil:'domcontentloaded'});
     const link=page.locator('.kvlrv2-row .kvlrv2-name-link[href*="id='+TARGET+'"]');
     await link.waitFor({state:'visible',timeout:20000});requireTrue(await link.count()===1,207);
     await link.click();
     const result=await commonProfileEvidence(page,'.kvlrv2-detail',expected.target);
     verifyIdentity(result);
     const catalog=await catalogEvidence(page,expected.target,expected.catalogIds);
     requireTrue(catalog.catalog_ids_match&&catalog.school_source_file_count===expected.schoolFileCount&&
      catalog.catalog_unique_count===catalog.catalog_count&&
      catalog.target_count===1&&catalog.catalog_dob_preserved&&catalog.catalog_identity_preserved,206);
     return {...result,...catalog};
    });
    await view(context,4,COLLISION,async page=>{
     await page.goto(BASE+'/player.html?id='+COLLISION,{waitUntil:'domcontentloaded'});
     await page.locator('.pd-identity-choice').waitFor({state:'visible',timeout:20000});
     const result=await page.evaluate(id=>({
      ambiguity_preserved:window.KVL_PROFILE_CONTEXT?.id===id&&window.KVL_PROFILE_CONTEXT?.level==='ambiguous',
      choice_count:document.querySelectorAll('.pd-identity-choice').length,
      scope_link_count:document.querySelectorAll('.pd-identity-choice a[href*="id='+id+'"][href*="scope="]').length,
      pro_link_present:!!document.querySelector('.pd-identity-choice a[href*="scope=pro"]'),
      national_link_present:!!document.querySelector('.pd-identity-choice a[href*="scope=national"]'),
      resolved_profile_count:document.querySelectorAll('#playerArea .pd-title').length}),COLLISION);
     requireTrue(result.ambiguity_preserved&&result.choice_count===1&&result.scope_link_count===2&&
      result.pro_link_present&&result.national_link_present&&result.resolved_profile_count===0,208);
     return result;
    });
    for(const [number,scope,wanted] of [[5,'pro',expected.professional],[6,'national',expected.national]]){
     await view(context,number,COLLISION,async page=>{
      await page.goto(BASE+'/player.html?id='+COLLISION+'&scope='+scope,{waitUntil:'domcontentloaded'});
      const result=await detailEvidence(page,wanted,scope);verifyIdentity(result);
      requireTrue(result.private_or_compare_controls===0,209);
      return result;
     });
    }
    await view(context,7,expected.professional.id,async page=>{
     await page.goto(BASE+'/player.html?id='+expected.professional.id,{waitUntil:'domcontentloaded'});
     const result=await detailEvidence(page,expected.professional);verifyIdentity(result);return result;
    });
    await view(context,8,expected.professional.id,async page=>{
     await page.goto(BASE+'/teams.html?category=pro&gender=men&league=vleague&season=2026-27&team=KAL',{waitUntil:'domcontentloaded'});
     const link=page.locator('.kvlrv2-row .kvlrv2-name-link[href*="id='+expected.professional.id+'"]');
     await link.waitFor({state:'visible',timeout:20000});requireTrue(await link.count()===1,207);await link.click();
     const result=await commonProfileEvidence(page,'.kvlrv2-detail',expected.professional);verifyIdentity(result);return result;
    });
    await view(context,9,'name-corrections',async page=>{
     const changes=corrections.registry.name_corrections;
     await page.goto(BASE+'/players.html?id='+changes[0].id,{waitUntil:'domcontentloaded'});
     const first={id:changes[0].id,name:changes[0].after,dob:changes[0].dob};
     verifyIdentity(await commonProfileEvidence(page,'#profileDialog[open]',first));
     const result=await page.evaluate(async expected=>{
      const catalog=await window.KVLPlayerCatalogReady;
      return {correct_names:expected.every(r=>catalog.filter(p=>p.playerId===r.id&&p.nameKo===r.after&&p.birthDate===r.dob).length===1),correction_count:expected.length};
     },changes);requireTrue(result.correct_names&&result.correction_count===3,211);return result;
    });
    for(const wanted of CONFIRMED_SCHOOL){
     await view(context,11,wanted.id,async page=>{
      await page.goto(BASE+'/players.html?id='+wanted.id,{waitUntil:'domcontentloaded'});
      const result=await commonProfileEvidence(page,'#profileDialog[open]',wanted);
      verifyIdentity(result);return result;
     });
     await view(context,12,wanted.id,async page=>{
      await page.goto(BASE+'/player.html?id='+wanted.id,{waitUntil:'domcontentloaded'});
      const result=await detailEvidence(page,wanted);verifyIdentity(result);return result;
     });
    }
    for(const legacy of corrections.registry.id_corrections.filter(r=>r.old_id>='KVL-P-001646')){
     await view(context,10,legacy.old_id,async page=>{
      await page.goto(BASE+'/player.html?id='+legacy.old_id,{waitUntil:'domcontentloaded'});
      const choice=page.locator('.pd-identity-choice');await choice.waitFor({state:'visible',timeout:20000});
      requireTrue(await choice.locator('a').count()===1,212);
      await choice.locator('a[href*="scope=pro"]').click();
      const expected={id:legacy.new_id,name:legacy.name,dob:legacy.dob||'-'};
      // The reviewed KOVO date is display-only. Keep the identity record empty.
      if(legacy.old_id==='KVL-P-001646'){
       requireTrue(legacy.new_id==='KVL-P-001843'&&legacy.name==='박상우'&&legacy.dob===null,214);
       expected.dob='2003-08-08 (KOVO 표기)';
      }
      const result=await detailEvidence(page,expected,'pro');verifyIdentity(result);
      requireTrue(result.private_or_compare_controls===0,209);return {...result,private_owner_not_exposed:true};
     });
    }
   }finally{await context.close()}
  }
  requireTrue(record.completed_view_count===record.expected_view_count,210);
  requireTrue(record.network.non_get_aborted===0&&record.network.beacon_aborted===0&&record.network.route_errors===0&&
   record.network.path_aborted===0&&record.network.local_missing===0&&
   record.private_writes_blocked===0&&record.page_error_count===0,211);
  record.passed=true;save();console.log(JSON.stringify(record));
 }finally{await browser.close()}
}

if(require.main===module)main().catch(error=>{
 record.passed=false;record.failure_count++;
 // Deliberately omit raw Error/message/stack, DOM, request URLs and screenshots.
 record.failure={phase,width,code:error instanceof Failure?error.code:900};
 try{save()}catch{record.report_write_failed=true}
 console.log(JSON.stringify(record));process.exitCode=1;
});
