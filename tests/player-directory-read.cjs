const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs');
const out=process.argv[2], web=out+'/web/';
const bundle=JSON.parse(fs.readFileSync(out+'/server.json'));
const omit=new Set(JSON.parse(fs.readFileSync(out+'/omit.json')));
assert.equal(omit.size,98);
assert(!fs.existsSync(web+'data/player-updates'));
const notices='data/kovo/official-notices/2026-27/';
assert(!fs.existsSync(web+notices));
const protectedInputs={
  "kovo-cup-men": "data/competitions/kovo-cup-men-2026/rosters.json",
  "kovo-cup-women": "data/competitions/kovo-cup-women-2026/rosters.json",
  "university-league-men": "data/competitions/university-league-men-2026/rosters.json",
  "university-league-women": "data/competitions/university-league-women-2026/rosters.json",
  "draft-applicants": "data/draft-applicants/2026-27/applicants.json",
  "draft-player-links": "data/draft-applicants/2026-27/player-links.json",
  "draft-results": "data/draft-applicants/2026-27/results.json",
  "draft-education-v1": "data/draft-applicants/2026-27/education-v1.json",
  "draft-list-details": "data/draft-applicants/2026-27/list-details.json",
  "draft-women-list-details": "data/draft-applicants/2026-27/women-list-details.json",
  "draft-bridge": "data/kovo/official-notices/2026-27/draft_registration_bridge.json",
  "avc-cup": "data/competition/avc-men-cup-2026-men-rosters.json",
  "japan-select": "data/competitions/west-japan-university-select-2026.json",
  "games-women": "data/competitions/asian-games-women-2026/rosters.json",
  "games-men": "data/competitions/asian-games-men-2026/rosters.json",
  "vnl-men-data": "data/competitions/vnl-men-2026/data.json",
  "avc-continental": "data/competitions/avc-men-continental-2026-rosters.json",
  "avc-continental-a": "data/competitions/avc-men-continental-2026-rosters-a.json",
  "avc-continental-b": "data/competitions/avc-men-continental-2026-rosters-b.json",
  "avc-continental-c": "data/competitions/avc-men-continental-2026-rosters-c.json"
};
for(const [key,path] of Object.entries(protectedInputs)){
  const source=JSON.parse(fs.readFileSync(path));
  assert.equal(bundle[key].admin,true);
  assert.deepEqual(bundle[key].value,source);
  if(key==='vnl-men-data'){
    assert(source.rosters && source.matches.length);
    delete source.rosters;
    assert.deepEqual(JSON.parse(fs.readFileSync(web+path)),source);
  }else assert(omit.has(path));
}
const indexPath='data/team-rosters/v-league/index.json';
const expectedIndex=JSON.parse(fs.readFileSync(indexPath));
for(const season of expectedIndex.seasons){
  for(const key of ['projection','reviewQueue','changeEvents']){
    if(key in season)assert(omit.has(season[key]));
    delete season[key];
  }
}
assert.deepEqual(JSON.parse(fs.readFileSync(web+indexPath)),expectedIndex);
assert.equal([...omit].filter(p=>p.startsWith('data/seed/player_master_registration_batch_')).length,14);
assert.equal(fs.existsSync(web+'data/seed'),false);
assert(omit.has('data/entries/vnl-2026-men-v25.json'));
assert(bundle.entries?.admin && bundle.entries.value);
for (const path of omit)assert.equal(fs.existsSync(web+path),false);
const site='https://kvolleylab.com/';
(async()=>{
 const {endpoint}=await import('../supabase/functions/directory-read/handler.mjs');
 const builder=require('../scripts/player_directory.cjs');
 const expected=builder.directory(await builder.catalog());
 const browser=await chromium.launch(process.env.CHROMIUM?{executablePath:process.env.CHROMIUM}:{});
 try{
 for(const [role,width] of [['admin',1180],['member',360],['guest',390],['inactive',1180],['offline',390]]){
   const page=await browser.newPage({viewport:{width,height:820}});
   const leaks=[],errors=[],keys=new Set();
   const serve=endpoint(async token=>token===role?{id:role,is_anonymous:false}:null,async(actor,key)=>{
     keys.add(key);
     if(actor==='offline')throw Error();
     if(actor!=='admin')return;
     const row=bundle[actor==='admin'&&key==='timeline'?'timeline-all':key];
     if(row&&(!row.admin||actor==='admin'))return row;
   });
   page.on('pageerror',err=>errors.push([page.url().split('/').at(-1),err.message.slice(0,90)]));
   await page.route('**/*',async route=>{
     const req=route.request(),url=new URL(req.url()),name=url.pathname.slice(1);
     if(url.origin!==site.slice(0,-1))return route.abort();
     if(omit.has(name)||name.startsWith('_directory/')){
       leaks.push(name);return route.abort();
     }
     if(name==='assets/js/kvl-supabase-browser-v1.mjs')return route.fulfill({contentType:'text/javascript',body:`
       const id='${role}',session=id==='guest'?null:{user:{id}};
       export const KVL_SUPABASE_URL='',supabase={auth:{
         onAuthStateChange(cb){(window.callbacks??=[]).push(cb);return {data:{subscription:{unsubscribe(){}}}}},
         async getUser(){return {data:{user:session?.user}}},
         async getSession(){return {data:{session}}}
       },functions:{async invoke(name,{body}){
         if(name==='member-access')return id==='admin'
           ?{data:{access:true,role:'admin',account_status:'active'}}
           :{data:{access:false,account_status:'admin_only'},error:{context:{status:403}}};
         if(name!=='directory-read')return {error:{}};
         const r=await fetch('/test-read',{method:'POST',headers:{authorization:'Bearer '+id},body:JSON.stringify(body)});
         return r.ok?{data:await r.json()}:{error:{context:r}};
       }}};
     `});
     if(name==='test-read'){
       const r=await serve(new Request(req.url(),{method:'POST',headers:req.headers(),body:req.postData()}));
       return route.fulfill({status:r.status,contentType:'application/json',body:await r.text()});
     }
     if(!name||name.includes('..'))return route.abort();
     const path=web+name;
     return fs.existsSync(path)&&fs.statSync(path).isFile()?route.fulfill({path}):route.fulfill({status:404,body:''});
   });
   await page.goto(site+'players.html');
   const result=await page.evaluate(async()=>{
     try{
       const list=await window.KVLPlayerCatalogReady;
       return [list.length,list.filter(p=>p.playerId.startsWith('KVL-I-')).length,list.filter(p=>p.level==='professional').length];
     }catch{return []}
   });
   console.log(role,width,result,keys.size,errors.slice(0,3));
   // The live UI is admin-only. Exercise the lower-level member scope separately.
   if(role!=='admin'){
     await page.locator('.kvl-member-gate').waitFor({state:'visible',timeout:5000});
     assert.equal(await page.locator('#resultCount').isVisible(),false);
   }
   if(role==='admin'){
     const actual=await page.evaluate(async()=>(await window.KVLPlayerCatalogReady).map(p=>[p.playerId,p.nameKo,p.clubTeam||p.school||p.team||'',p.position,String(p.jersey??''),p.season,p.level]).sort());
     const ref=expected.map(p=>[p.id,p.name,p.team,p.position,p.jersey,p.season,p.level]).sort();
     assert.equal(JSON.stringify(actual)===JSON.stringify(ref),true,'catalog fields changed');
     assert.deepEqual(result,[2047,221,292]);
     await page.getByText(/검색 결과\s*2,047\s*명/).first().waitFor({timeout:6000});
     assert.equal(await page.locator('.kvl-member-gate').count(),0);
     await page.goto(site+'player.html?id=KVL-P-001659');
     await page.getByText('나웅진',{exact:true}).first().waitFor({timeout:8000});
     await page.getByText(/2026-12-21 공시/).first().waitFor({timeout:6000});
     await page.goto(site+'competition-engine.html?competition=vnl-men-2026');
     await page.locator('body[data-kvl-render-state="ready"]').waitFor({state:'attached',timeout:10000});
     assert.equal(await page.evaluate(()=>Object.keys(window.KVL_COMPETITION_V2_DATA.rosters).length>0),true);
     await page.goto(site+'draft-hub.html');
     assert.equal(await page.evaluate(async()=>{
       const mod=await import('/assets/js/draft-history-v1.mjs');
       return (await mod.loadDraftSeason('2026-27')).rows.length;
     }),117);
   }else{
     assert.deepEqual(result,[]);
     await page.locator('#directory-notice').waitFor({state:'attached',timeout:5000});
     if(role==='member'){
       for(const path of ['player.html?id=KVL-P-001659','player.html?id=KVL-I-000230','brazil.html']){
         await page.goto(site+path);
         await page.waitForLoadState('networkidle');
         assert.equal(await page.locator('.pd-title, #ntActiveBody .nt-pos').count(),0);
       }
     }
     if(role==='guest'){
       for(const path of ['domestic/profile.html?id=KVL-P-000001','university-team.html?school=INHA','player-search.html','growth-timeline.html','domestic/timeline.html',
          'archive/university-competition-goseong-legacy-20260923.html',
          'archive/university-competition-danyang-legacy-20260925.html']){
         await page.goto(site+path);
         await page.locator('#directory-notice a').waitFor({state:'attached',timeout:5000});
         assert.ok(await page.locator('.kvl-member-gate:visible,#directory-notice:visible').count());
         assert.equal(await page.locator('#directory-notice a').getAttribute('href'),'/');
         assert.equal(await page.locator('a[href*="player.html?id="]').count(),0);
       }
       assert.equal(keys.size,0);
     }
   }
   assert.deepEqual(errors,[]);
   if(role==='admin'){
     const pages=fs.readdirSync(web,{recursive:true}).filter(p=>p.endsWith('.html')&&
       fs.readFileSync(web+p,'utf8').includes('/assets/js/directory-reader.js'));
     assert.equal(pages.length,45);
     assert.ok(pages.includes('university-women-rosters.html'));
     for(const name of pages){
       const response=await page.goto(site+name,{waitUntil:'load'});
       assert.equal(response.status(),200);
       assert.equal(await page.evaluate(()=>typeof window.fetch),'function');
       if(await page.locator('[data-national-team]').count()){
         await page.locator('#ntActiveBody tr .nt-pos').first().waitFor({timeout:5000});
       }
     }
     console.log('Page loads',pages.length,'errors',errors.slice(0,6));assert.deepEqual(errors,[]);
   }
   if(role==='admin'){
     await page.goto(site+'players.html');
     await page.evaluate(()=>window.KVLPlayerCatalogReady.then(()=>true));
     assert.equal(await page.evaluate(()=>{
       for(const fn of window.callbacks)fn('SIGNED_OUT',null);
       return document.documentElement.style.visibility;
     }),'hidden');
   }
   await page.goto(site+'players.html');
   const granted=await page.evaluate(async inputs=>Promise.all(inputs.map(async path=>{
     try{
       const r=await fetch('/'+path+'?verify=1');
       if(!r.ok)return false;
       const data=await r.json();
       return path.includes('vnl-men-2026')?!!data.rosters:!!data;
     }catch{return false}
   })),Object.values(protectedInputs));
   assert.deepEqual(granted,Object.keys(protectedInputs).map(()=>role==='admin'));
   assert.deepEqual(leaks,[]);
   await page.close();
 }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
