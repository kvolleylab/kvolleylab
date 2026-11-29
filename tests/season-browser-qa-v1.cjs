'use strict';
// Real Chromium paints the branch HTML/CSS/JS. Network responses are restricted
// to checked-in public files and a separately labelled synthetic future proposal.
// This is pre-release browser QA, NOT a live KOVO observation or Pages receipt.
const fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const assert=require('node:assert/strict'),crypto=require('node:crypto');
const {execFileSync}=require('node:child_process');
const {chromium}=require(process.env.KVL_PLAYWRIGHT_PATH||'playwright');
const ROOT=path.resolve(__dirname,'..'),BASE='https://kvolleylab.com';
const OUT=path.join(process.env.RUNNER_TEMP||os.tmpdir(),'kvl-season-browser-qa');
const PUBLIC='/config/automation/vleague-active-public.json';
const MIME={'.html':'text/html','.css':'text/css','.js':'application/javascript','.mjs':'application/javascript','.json':'application/json','.svg':'image/svg+xml','.png':'image/png','.webp':'image/webp','.jpg':'image/jpeg','.jpeg':'image/jpeg','.woff2':'font/woff2','.woff':'font/woff','.ico':'image/x-icon'};
fs.mkdirSync(OUT,{recursive:true});
const report={schema_version:1,status:'RUNNING',sha:process.env.GITHUB_SHA||'local',
 scope:'Real Chromium branch rendering. Frozen checked-in public records and separate synthetic future proposal. No production access, no authenticated services, no MASTER writes, no live acceptance claim.',
 viewports:[1440,390,360],cases:[],errors:[]};
const write=()=>fs.writeFileSync(path.join(OUT,'report.json'),JSON.stringify(report,null,2)+'\n');
const json=relative=>JSON.parse(fs.readFileSync(path.join(ROOT,relative),'utf8'));
function currentData(){
 const data=Object.fromEntries(['men','women'].map(g=>[g,json(`data/competitions/v-league-${g}-2026-27/data.json`)]));
 const now=Math.max(...Object.values(data).map(d=>Date.parse(d.updatedAt)));
 assert(Number.isFinite(now),'Checked-in source observation time required');
 const targets=Object.fromEntries(Object.entries(data).map(([g,d])=>{
  const finals=d.matches.filter(m=>m.status==='final'&&m.scoreVerification===true&&m.score?.sets?.length);
  finals.sort((a,b)=>(a.date+'T'+a.time).localeCompare(b.date+'T'+b.time)||a.id.localeCompare(b.id));
  assert(finals.length,'Current snapshot must retain completed results');return [g,finals.at(-1)];
 }));
 return {name:'checked-in-current',season:'2026-27',data,now,targets,overlay:null,manifest:null,
  evidence:Object.fromEntries(['men','women'].map(g=>[g,{updatedAt:data[g].updatedAt,matchId:targets[g].id,
   sha256:crypto.createHash('sha256').update(fs.readFileSync(path.join(ROOT,`data/competitions/v-league-${g}-2026-27/data.json`))).digest('hex')}]))};
}
function futureData(){
 const temporary=execFileSync('python3',['-c',[
  'import sys,tempfile,json',
  'from pathlib import Path',
  "sys.path[:0]=['scripts','tests']",
  'from test_kvl_season_prepare import previous_repository,observed',
  'from kvl_season_prepare import prepare,write_proposal',
  "repo=Path.cwd();root=Path(tempfile.mkdtemp(prefix='kvl-season-browser-fixture-'))",
  'previous_repository(root)',
  "for gender in ('men','women'):",
  " p=root/f'data/competitions/v-league-{gender}-2026-27/data.json'",
  " data=json.loads(p.read_text());real=json.loads((repo/f'data/competitions/v-league-{gender}-2026-27/data.json').read_text())",
  " for i,team in enumerate(data['participants']):team['logo']=real['participants'][i]['logo']",
  " p.write_text(json.dumps(data,ensure_ascii=False))",
  "result=prepare(root,observed(),previous='2026-27')",
  "write_proposal(root,result,root/'data/automation/season-proposals/2027-28')",
  'print(root)'
 ].join('\n')],{cwd:ROOT,encoding:'utf8'}).trim();
 const overlay=path.join(temporary,'data/automation/season-proposals/2027-28/candidate');
 const data=Object.fromEntries(['men','women'].map(g=>[g,JSON.parse(fs.readFileSync(path.join(overlay,`data/competitions/v-league-${g}-2027-28/data.json`),'utf8'))]));
 return {name:'synthetic-future',season:'2027-28',temporary,overlay,data,
  now:Date.parse(data.men.matches[0].date+'T00:00:00+09:00'),targets:{men:data.men.matches[0],women:data.women.matches[0]},
  manifest:{schema_version:1,active:true,season:'2027-28',previous_season:'2026-27',starts_at:'2027-10-01T00:00:00+09:00',ends_at:'2028-05-01T00:00:00+09:00',approval_reference:'https://github.com/kvolleylab/kvolleylab/actions/runs/123456'},
  evidence:{kind:'SYNTHETIC_REGRESSION_ONLY',producer:'kvl_season_prepare.prepare with test_kvl_season_prepare fixtures',activation:'none; manifest exists only in isolated browser interception'}};
}
async function intercept(context,scenario,record){
 await context.route('**/*',async route=>{
  const request=route.request(),url=new URL(request.url());
  if(request.method()!=='GET'){record.blocked_requests.push({method:request.method(),origin:url.origin});return route.abort();}
  if(url.origin!==BASE){record.blocked_requests.push({method:'GET',origin:url.origin});return route.abort();}
  record.requests.push(url.pathname);
  if(url.pathname===PUBLIC)return route.fulfill({status:scenario.manifest?200:404,contentType:'application/json',body:JSON.stringify(scenario.manifest||{status:'NOT_CONFIGURED'})});
  const relative=decodeURIComponent(url.pathname==='/'?'/index.html':url.pathname);
  const roots=scenario.overlay?[scenario.overlay,ROOT]:[ROOT];
  for(const root of roots){
   const target=path.resolve(root,'.'+relative);
   if(!target.startsWith(root+path.sep))return route.fulfill({status:403,body:''});
   try{
    if(!fs.statSync(target).isFile())continue;
    if(!fs.realpathSync(target).startsWith(fs.realpathSync(root)+path.sep))return route.fulfill({status:403,body:''});
    return route.fulfill({status:200,contentType:MIME[path.extname(target)]||'application/octet-stream',body:fs.readFileSync(target)});
   }catch{/* Check the next read-only overlay. */}
  }
  record.missing_files.push(url.pathname);return route.fulfill({status:404,body:''});
 });
}
async function fits(page,width){
 const geometry=await page.evaluate(()=>({width:innerWidth,clientWidth:document.documentElement.clientWidth,scrollWidth:document.documentElement.scrollWidth}));
 assert.equal(geometry.width,width,'actual Chromium viewport must match the requested width');
 assert(geometry.scrollWidth<=width+2,'horizontal page overflow: '+JSON.stringify(geometry));
 return geometry;
}
async function pointsFit(locator){
 const boxes=await locator.evaluateAll(nodes=>nodes.map(node=>{
  const r=node.getBoundingClientRect();return {text:node.textContent.trim(),x:r.x,y:r.y,right:r.right,bottom:r.bottom,width:r.width,height:r.height};
 }));
 assert(boxes.every(box=>box.width>0&&box.height>0),'set point text must be visibly laid out');
 for(let i=0;i<boxes.length;i++)for(let j=i+1;j<boxes.length;j++){
  const a=boxes[i],b=boxes[j];
  const overlap=Math.min(a.right,b.right)-Math.max(a.x,b.x)>.5&&Math.min(a.bottom,b.bottom)-Math.max(a.y,b.y)>.5;
  assert(!overlap,'set point text boxes overlap: '+JSON.stringify([a,b]));
 }
 return boxes;
}
async function imagesDecode(locator){
 return locator.locator('img').evaluateAll(async nodes=>{
  const results=await Promise.all(nodes.map(async image=>{try{await image.decode();}catch{}return {path:new URL(image.currentSrc||image.src,location.href).pathname,complete:image.complete,width:image.naturalWidth};}));
  if(results.some(image=>!image.complete||image.width===0))throw Error('Score/team image did not decode: '+JSON.stringify(results));
  return results;
 });
}
async function checkCard(card,match,kind){
 await card.scrollIntoViewIfNeeded();await card.waitFor({state:'visible',timeout:15000});
 const score=kind==='home'?'.match-score':kind==='summary'?'.dv2-summary-score':'.kvl1180-score';
 const points=kind==='home'?'.set-scores abbr':kind==='summary'?'.dv2-summary-sets > span':'.kvl1180-set-scores > span';
 if(match.status==='final'){
  assert.equal((await card.locator(score).innerText()).trim(),kind==='schedule'?`${match.score.home}-${match.score.away}`:`${match.score.home} : ${match.score.away}`);
  assert.deepEqual(await card.locator(points).allTextContents(),match.score.sets.map(p=>kind==='schedule'?`${p.home}-${p.away}`:`${p.home}–${p.away}`));
 }else{
  assert.equal((await card.locator(score).innerText()).trim(),'VS');assert.equal(await card.locator(points).count(),0);
 }
 const boxes=await pointsFit(card.locator(points));
 assert(boxes.every(point=>!/[1-5]세트/.test(point.text)),'visible set points must omit set labels');
 return {matchId:match.id,score:await card.locator(score).innerText(),points:boxes,images:await imagesDecode(card)};
}
async function runCase(browser,scenario,width,kind,gender){
 const name=kind+(gender?'-'+gender:''),record={scenario:scenario.name,name,width,status:'RUNNING',requests:[],missing_files:[],blocked_requests:[],page_errors:[]};
 report.cases.push(record);write();
 const context=await browser.newContext({viewport:{width,height:width===1440?1000:844},deviceScaleFactor:1,locale:'ko-KR',timezoneId:'Asia/Seoul',serviceWorkers:'block'});
 await intercept(context,scenario,record);
 const page=await context.newPage();page.on('pageerror',e=>record.page_errors.push(e.message.slice(0,500)));
 // Freeze only wall-clock date, not timers. Real browser layout/network/rendering
 // are untouched. Checked-in result selection must be reproducible after midnight.
 await page.clock.setFixedTime(new Date(scenario.now));
 try{
  const slug=`v-league-${gender||'women'}-${scenario.season}`;
  const route=kind==='home'?'/index.html':kind==='entry'?'/v-league.html?gender=women':kind==='archive'?'/v-league.html?competition=v-league-men-2026-27&view=schedule':`/competition-engine.html?competition=${slug}&view=${kind}`;
  const response=await page.goto(BASE+route,{waitUntil:'domcontentloaded',timeout:30000});assert(response?.ok(),'page response failed');
  if(kind==='entry'||kind==='archive'){
   const expected=kind==='archive'?'v-league-men-2026-27':slug;
   await page.waitForURL(url=>url.pathname==='/competition-engine.html'&&url.searchParams.get('competition')===expected,{timeout:15000});
   await page.locator('body[data-kvl-render-state="ready"]').waitFor({timeout:20000});
   record.destination=new URL(page.url()).pathname+new URL(page.url()).search;
   record.screenshot=`${scenario.name}-${width}-${name}.png`;
   await page.screenshot({path:path.join(OUT,record.screenshot)});
  }else if(kind==='home'){
   await page.locator('#home-matches[aria-busy="false"]').waitFor({timeout:20000});
   const host=page.locator('#home-matches');await host.scrollIntoViewIfNeeded();
   record.cards=[];
   for(const g of ['men','women']){
    const card=host.locator(`[data-match-id="${scenario.targets[g].id}"]`);assert.equal(await card.count(),1,'both division targets must appear at home');
    record.cards.push(await checkCard(card,scenario.targets[g],'home'));
   }
   for(const link of await page.locator('.quick-tags a,.home-bar a').all())if((await link.innerText()).includes('V-리그'))assert.equal(new URL(await link.getAttribute('href'),BASE).searchParams.get('competition'),`v-league-men-${scenario.season}`);
   record.screenshot=`${scenario.name}-${width}-${name}.png`;await host.screenshot({path:path.join(OUT,record.screenshot)});
  }else{
   await page.locator('body[data-kvl-render-state="ready"]').waitFor({timeout:20000});
   assert.equal(await page.locator('.kvl1180-match-row').count(),scenario.data[gender].matches.length);
   let host;
   if(kind==='overview'){
    host=page.locator('.dv2-overview-matches');await host.locator('[data-summary-gender="women"] .dv2-summary-game').first().waitFor({timeout:15000});
    record.cards=[];
    for(const g of ['men','women']){
     const card=host.locator(`[data-summary-gender="${g}"] [data-match-id="${scenario.targets[g].id}"]`);assert.equal(await card.count(),1,'both divisions must use the selected season');
     record.cards.push(await checkCard(card,scenario.targets[g],'summary'));
    }
   }else{
    host=page.locator(`.kvl1180-match-row[data-match-id="${scenario.targets[gender].id}"]`);
    record.cards=[await checkCard(host,scenario.targets[gender],'schedule')];
   }
   await host.scrollIntoViewIfNeeded();
   record.screenshot=`${scenario.name}-${width}-${name}.png`;await host.screenshot({path:path.join(OUT,record.screenshot)});
  }
  record.geometry=await fits(page,width);
  assert.deepEqual(record.page_errors,[],'unexpected browser JavaScript errors');
  assert.equal(record.missing_files.filter(p=>/\.(?:js|mjs|css|json)$/.test(p)).length,0,'missing branch script/style/data requests');
  record.status='PASS';
 }catch(error){
  record.status='FAIL';record.error=String(error.stack||error).slice(0,2500);
  record.failure_screenshot=`${scenario.name}-${width}-${name}-failure.png`;
  try{await page.screenshot({path:path.join(OUT,record.failure_screenshot)});}catch{}
 }finally{await context.close();write();}
}
async function main(){
 let browser,future;
 try{
  const current=currentData();future=futureData();
  report.scenarios=[current,future].map(({name,season,now,evidence})=>({name,season,frozen_clock:new Date(now).toISOString(),evidence}));write();
  browser=await chromium.launch({headless:true});report.browser=browser.version();
  for(const scenario of [current,future])for(const width of report.viewports){
   await runCase(browser,scenario,width,'home');
   for(const gender of ['men','women'])for(const view of ['overview','schedule'])await runCase(browser,scenario,width,view,gender);
   await runCase(browser,scenario,width,'entry');
   if(scenario===future)await runCase(browser,scenario,width,'archive');
  }
  report.status=report.cases.every(c=>c.status==='PASS')?'PASS':'FAIL';
 }catch(error){report.status='FAIL';report.errors.push(String(error.stack||error).slice(0,2500));}
 finally{
  if(browser)await browser.close();if(future?.temporary)fs.rmSync(future.temporary,{recursive:true,force:true});
  write();console.log(JSON.stringify({status:report.status,browser:report.browser,passed:report.cases.filter(c=>c.status==='PASS').length,total:report.cases.length,report:path.join(OUT,'report.json'),errors:report.errors,failures:report.cases.filter(c=>c.status==='FAIL').map(({scenario,name,width,error})=>({scenario,name,width,error}))},null,2));
  if(report.status!=='PASS')process.exitCode=1;
 }
}
main();
