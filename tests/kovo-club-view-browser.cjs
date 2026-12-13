'use strict';
// Use only local files. Mock auth in a fresh, offline browser context.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require(process.env.KVL_PLAYWRIGHT_PATH||'playwright');
const root=path.resolve(__dirname,'..'), origin='https://kvl-preview.test';
const tick=String.fromCharCode(96);
const mock=fs.readFileSync(path.join(__dirname,'common-player-profile-browser-v1.cjs'),'utf8').split('const stub='+tick)[1].split(tick+';')[0];
const types={'.html':'text/html','.css':'text/css','.js':'application/javascript','.mjs':'application/javascript','.json':'application/json','.svg':'image/svg+xml','.png':'image/png','.webp':'image/webp','.jpg':'image/jpeg'};
const men='/data/competitions/v-league-men-2026-27/rosters.json',clubs='/data/team-rosters/v-league/club-view-2026-27.json';
const paths=['/teams.html?category=pro&gender=men&league=vleague&season=2026-27&team=','/competition-engine.html?competition=v-league-men-2026-27&view=rosters&team='];
async function check(browser,width){
 const ctx=await browser.newContext({viewport:{width,height:880},serviceWorkers:'block'});
 const scenario=process.env.KVL_CLUB_TEST_SCENARIO;
 let mode='base';
 await ctx.route('**/*',route=>{
  const u=new URL(route.request().url()),p=decodeURIComponent(u.pathname);
  if(u.origin!==origin||route.request().method()!=='GET')return route.abort();
  const contentType=types[path.extname(p)]||'application/octet-stream';
  if(p.endsWith('/vendor/supabase-js-2.84.0.mjs'))return route.fulfill({contentType,body:mock});
  if(p.endsWith('/member-access-gate-v1.mjs'))return route.fulfill({contentType,body:''});
  const folder=mode!=='base'&&(p===men||p===clubs&&mode==='fresh')?path.resolve(scenario):root;
  const file=path.resolve(folder,'.'+p);
  if(!file.startsWith(folder+path.sep)||!fs.existsSync(file)||!fs.statSync(file).isFile())return route.fulfill({status:404,body:''});
  return route.fulfill({contentType,path:file});
 });
 const page=await ctx.newPage(),errors=[];
 page.on('pageerror',e=>errors.push(e.message.slice(0,140)));
 page.setDefaultTimeout(4800);
 const rows=page.locator('.kvlrv2 [data-choice]'),current=page.locator('[data-period=current]'),season=page.locator('[data-period=season]');
 const count=async(expected,withKpi)=>{
  assert.equal(await rows.count(),expected);
  if(withKpi)assert.equal(await page.locator('.kvlrv2 .kvl-roster-kpis strong').first().innerText(),expected+'명');
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'page overflow');
 };
 try{
  for(const [i,base] of paths.entries()){
   for(const [code,n,total] of [['KAL',20,22],['WRC',22,24],['KBI',24,25],['SFB',23,25]]){
    if(process.env.KVL_ONLY_CLUB && code!==process.env.KVL_ONLY_CLUB)continue;
    await page.goto(origin+base+code);
    await current.waitFor();await count(n,i===0);
    await season.click();await count(total,i===0);
    if(code==='SFB'){
     for(const name of ['황두연','손현종']){
      assert.match(await rows.filter({hasText:name}).innerText(),/자유신분 공시/);
     }
    }
    if(code==='KBI')assert.match(await rows.filter({hasText:'리누스'}).innerText(),/구단 명단 미표시/);
    await current.click();await count(n,i===0);
    if(code==='SFB')assert.equal(await rows.filter({hasText:/황두연|손현종/}).count(),0);
    if(code==='KAL'){
     await rows.filter({hasText:'이준'}).first().locator('.kvlrv2-number').click();
     await page.getByText('2026-10-27 전역 등록 · KOVO 공시',{exact:true}).first().waitFor({state:'attached'});
    }
    console.log('OK',width,i,code,n,total);
   }
   if(scenario){
    for(mode of ['fresh','mixed']){
     await page.goto(origin+base+'WRC');
     await page.locator('.kvlrv2 [data-choice="96/마틴"]').waitFor({state:'attached'});
     await count(24,i===0);assert.equal(await current.count(),0);
     assert.equal(await rows.filter({hasText:'마틴'}).count(),1);
     console.log('OK',width,i,mode);
    }
    mode='base';
   }
  }
  assert.deepEqual(errors,[]);
 }catch(err){
  console.error(page.url(),errors,(await page.locator('body').innerText()).slice(0,420));
  throw err;
 }finally{await ctx.close()}
}
(async()=>{const b=await chromium.launch();try{for(const w of [390,1440])await check(b,w)}finally{await b.close()}})().catch(err=>{console.error(err);process.exitCode=1});
