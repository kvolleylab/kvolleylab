const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs');
const out=process.argv[2], web=out+'/web/';
const bundle=JSON.parse(fs.readFileSync(out+'/server.json'));
const omit=new Set(JSON.parse(fs.readFileSync(out+'/omit.json')));
assert.equal(omit.size,79);
assert(!fs.existsSync(web+'data/player-updates'));
const notices='data/kovo/official-notices/2026-27/';
assert.deepEqual(fs.readdirSync(web+notices),['draft_registration_bridge.json']);
const gamesPath='data/competitions/asian-games-women-2026/rosters.json';
const games=JSON.parse(fs.readFileSync(gamesPath));
for(const team of Object.values(games)){
  for(const player of team.players)delete player.salaryUsd;
}
assert.deepEqual(JSON.parse(fs.readFileSync(web+gamesPath)),games);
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
     if(actor==='inactive')return;
     if(actor==='member'&&key==='international')return {value:[]};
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
   if(role==='admin'||role==='member'){
     const actual=await page.evaluate(async()=>(await window.KVLPlayerCatalogReady).map(p=>[p.playerId,p.nameKo,p.clubTeam||p.school||p.team||'',p.position,String(p.jersey??''),p.season,p.level]).sort());
     const ref=expected.filter(p=>role==='admin'||p.scope!=='international').map(p=>[p.id,p.name,p.team,p.position,p.jersey,p.season,p.level]).sort();
     assert.equal(JSON.stringify(actual)===JSON.stringify(ref),true,'catalog fields changed');
     assert.deepEqual(result,role==='admin'?[2047,221,292]:[1826,0,292]);
     if(role==='admin'){
       await page.getByText(/검색 결과\s*2,047\s*명/).first().waitFor({timeout:6000});
       assert.equal(await page.locator('.kvl-member-gate').count(),0);
     }
     await page.goto(site+'player.html?id=KVL-P-001659');
     if(role==='admin'){
       await page.getByText('나웅진',{exact:true}).first().waitFor({timeout:8000});
       await page.getByText(/2026-12-21 공시/).first().waitFor({timeout:6000});
     }else{
       await page.locator('.kvl-member-gate').waitFor({state:'visible',timeout:5000});
       assert.equal(await page.locator('.pd-title').first().isVisible(),false);
     }
     if(role==='member'){
       await page.goto(site+'brazil.html');
       await page.locator('#directory-notice').waitFor({timeout:5000});
       assert.equal(await page.locator('#ntActiveBody .nt-pos').count(),0);
       await page.goto(site+'player.html?id=KVL-I-000230');
       await page.waitForLoadState('networkidle');
       assert.equal(await page.locator('.pd-title').count(),0);
     }
   }else{
     assert.deepEqual(result,[]);
     await page.locator('#directory-notice').waitFor({state:'attached',timeout:5000});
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
     assert.equal(pages.length,34);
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
   if(role==='member'){
     await page.goto(site+'players.html');
     await page.evaluate(()=>window.KVLPlayerCatalogReady.then(()=>true));
     assert.equal(await page.evaluate(()=>{
       for(const fn of window.callbacks)fn('SIGNED_OUT',null);
       return document.documentElement.style.visibility;
     }),'hidden');
   }
   assert.deepEqual(leaks,[]);
   await page.close();
 }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
