'use strict';
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require(process.env.KVL_PLAYWRIGHT_PATH||'playwright');
const ROOT=path.resolve(__dirname,'..'),BASE='https://kvolleylab.com',OUT=process.env.RUNNER_TEMP||'/tmp';
const mime={'.js':'application/javascript','.mjs':'application/javascript','.json':'application/json','.html':'text/html','.css':'text/css','.png':'image/png','.svg':'image/svg+xml','.jpg':'image/jpeg','.webp':'image/webp','.woff2':'font/woff2','.ico':'image/x-icon'};
const evidence={status:'RUNNING',views:[],sha:process.env.GITHUB_SHA||'local'};
const write=()=>fs.writeFileSync(path.join(OUT,'kvl-women-roadmap-browser-report.json'),JSON.stringify(evidence,null,2));
async function localPage(browser,width){
 const page=await browser.newPage({viewport:{width,height:900},deviceScaleFactor:1});
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.route('**/*',async route=>{
  const u=new URL(route.request().url());
  if(u.origin!==BASE)return route.abort();
  const file=path.resolve(ROOT,'.'+decodeURIComponent(u.pathname));
  if(!file.startsWith(ROOT+path.sep))return route.fulfill({status:403,body:''});
  if(/\/assets\/js\/(?:member-access-gate-v1|member-session-v1)\.mjs$/.test(file))return route.fulfill({status:200,body:'// UI test: no auth connection',contentType:'application/javascript'});
  try{return route.fulfill({status:200,body:fs.readFileSync(file),contentType:mime[path.extname(file)]||'application/octet-stream'})}catch{return route.fulfill({status:404,body:''})}
 });
 return {page,errors};
}
async function ready(page,gender,count){
 await page.waitForFunction(({gender,count})=>document.body.dataset.roadmapGender===gender&&document.querySelectorAll('#timeline [data-event]').length===count,{gender,count},{timeout:15000});
 await page.waitForFunction(()=>document.querySelector('#olympic-summary')?.dataset.cycle==='la2028',{},{timeout:12000});
}
async function run(){
 const browser=await chromium.launch({headless:true});
 try{
  for(const width of [1440,390,360]){
   const {page,errors}=await localPage(browser,width);
   try{
    await page.goto(BASE+'/olympic-roadmap.html?filter=all',{waitUntil:'domcontentloaded',timeout:20000});
    await ready(page,'men',65);
    assert.match(await page.locator('h1.national-journey-title').innerText(),/남자대표팀/);
    assert.match(await page.locator('.oq-korea').innerText(),/남자대표팀/);
    await page.locator('#roadmap-gender-women').click();
    await ready(page,'women',75);
    assert.match(await page.locator('h1.national-journey-title').innerText(),/여자대표팀/);
    assert.match(await page.locator('.oq-korea').innerText(),/여자대표팀/);
    assert.match(await page.locator('.oq-korea').innerText(),/2027 월드컵 출전 확정/);
    assert.equal(await page.locator('#roadmap-gender-women').getAttribute('aria-current'),'page');
    assert.equal(await page.locator('#roadmap-gender-men').getAttribute('aria-current'),null);
    assert.equal(await page.locator('#timeline [data-event^="kor-m-"]').count(),0);
    assert.equal(await page.locator('#timeline [data-event="kor-w-asian-games-women-2026"]').count(),1);
    await page.locator('[data-filter="failure"]').click();
    assert.equal(await page.locator('[data-filter="failure"]').getAttribute('aria-pressed'),'true');
    assert.equal(await page.locator('#timeline [data-event="kor-w-olympics-2024"]').count(),1);
    assert.equal(await page.locator('#timeline [data-event="kor-w-vnl-2025"]').count(),0);
    assert.match(await page.locator('#roadmap-gender-men').getAttribute('href'),/filter=failure/);
    await page.locator('[data-filter="all"]').click();
    await page.locator('#kor-w-asian-games-women-2026 > summary').click();
    assert.equal(await page.locator('#kor-w-asian-games-women-2026').evaluate(e=>e.open),true);
    assert.match(await page.locator('#kor-w-asian-games-women-2026').innerText(),/4위/);
    await page.waitForFunction(()=>document.querySelector('#kor-w-asian-games-women-2026')?.dataset.detailView==='compact-v1',{},{timeout:12000});
    await page.locator('#kor-w-asian-games-women-2026 .compact-more > summary').click();
    assert(await page.locator('#kor-w-asian-games-women-2026 .detail-sources a').count()>0);
    assert.match(await page.locator('#roadmap-audit-link').getAttribute('href'),/gender=women/);
    const layout=await page.evaluate(()=>({width:innerWidth,doc:document.documentElement.scrollWidth,body:document.body.scrollWidth,switchWidth:document.querySelector('.roadmap-gender-switch').getBoundingClientRect().width}));
    assert(layout.doc<=width+2&&layout.body<=width+2,'roadmap horizontal overflow: '+JSON.stringify(layout));
    assert(await page.locator('#roadmap-gender-women').isVisible());
    await page.screenshot({path:path.join(OUT,'kvl-women-roadmap-'+width+'.png')});
    await page.goto(BASE+'/olympic-roadmap.html?gender=women&cycle=brisbane2032&filter=all',{waitUntil:'domcontentloaded'});
    await page.waitForFunction(()=>document.querySelector('#olympic-summary')?.dataset.cycle==='brisbane2032',{},{timeout:12000});
    assert.equal(await page.locator('.oq-quota').count(),0);
    assert.match(await page.locator('#olympic-summary').innerText(),/공식 출전 규정 발표 전/);
    assert.match(await page.locator('.oq-korea').innerText(),/여자대표팀/);
    await page.goto(BASE+'/national-team.html?gender=women',{waitUntil:'domcontentloaded'});
    await page.waitForFunction(()=>document.querySelector('#roadmap-detail-link')?.getAttribute('href')?.includes('gender=women'),{},{timeout:12000});
    assert.match(await page.locator('#history .history-links a').first().getAttribute('href'),/gender=women/);
    assert.match(await page.locator('#history-scope').innerText(),/여자대표팀 기록/);
    await page.locator('#year-select').selectOption('2025');
    assert.match(await page.locator('#competition-cards a').first().getAttribute('href'),/gender=women/);
    await page.locator('.gender-switch button[data-gender="men"]').click();
    assert.equal(await page.locator('#roadmap-detail-link').getAttribute('href'),'olympic-roadmap.html');
    assert.equal(await page.locator('#history .history-links a').first().getAttribute('href'),'olympic-roadmap.html');
    await page.locator('#year-select').selectOption('2024');
    assert.equal(await page.locator('#competition-cards a').first().getAttribute('href'),BASE+'/olympic-roadmap.html');
    assert.deepEqual(errors,[],'JavaScript page errors');
    evidence.views.push({width,layout,menCount:65,womenCount:75,genderRouting:'PASS',filters:'PASS',details:'PASS',futureCycle:'PASS',homeLinks:'PASS'});write();
   }finally{await page.close();}
  }
  evidence.status='PASS';write();console.log(JSON.stringify(evidence));
 }finally{await browser.close();}
}
run().catch(error=>{evidence.status='FAIL';evidence.error=String(error.message);write();console.error(error);process.exitCode=1;});
