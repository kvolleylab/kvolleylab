'use strict';
const fs=require('node:fs');
const path=require('node:path');
const assert=require('node:assert/strict');
const {chromium}=require(process.env.KVL_PLAYWRIGHT_PATH||'playwright');
const {closeProPopup,verifyProPopup}=require('./team-roster-popup-qa-v3.cjs');
const {verifyRosterScrollChain,verifyDesktopRosterContainment}=require('./teams-directory-scroll-qa-v1.cjs');
const ROOT=path.resolve(__dirname,'..');
const OUT=process.env.RUNNER_TEMP||'/tmp';
const BASE='https://kvolleylab.com';
const MIME={'.js':'application/javascript','.mjs':'application/javascript','.html':'text/html','.css':'text/css','.json':'application/json','.svg':'image/svg+xml','.png':'image/png','.jpg':'image/jpeg','.webp':'image/webp','.webp':'image/webp','.ico':'image/x-icon','.woff2':'font/woff2'};
const json=p=>JSON.parse(fs.readFileSync(path.join(ROOT,p),'utf8'));
const men=json('data/competitions/v-league-men-2026-27/rosters.json'),women=json('data/competitions/v-league-women-2026-27/rosters.json');
const sum=o=>Object.values(o).reduce((a,t)=>a+t.players.length,0);
const report={status:'RUNNING',scenarios:[],warnings:[]};
const reportPath=path.join(OUT,'kvl-teams-directory-browser-report.json');
async function intercept(page){
 await page.route('https://kvolleylab.com/**',route=>{
  const u=new URL(route.request().url());
  const target=path.resolve(ROOT,'.'+decodeURIComponent(u.pathname));
  if(!target.startsWith(ROOT+path.sep))return route.fulfill({status:403,body:''});
  try{return route.fulfill({status:200,body:fs.readFileSync(target),contentType:MIME[path.extname(target)]||'application/octet-stream'})}
  catch{return route.fulfill({status:404,body:''})}
 });
 // The whole website is login-gated during private review. QA stubs only
 // the login overlay in its own browser context; production access control remains untouched.
 await page.route('https://kvolleylab.com/assets/js/member-access-gate-v1.mjs*',
  route=>route.fulfill({status:200,body:'// test-only access-gate stub',contentType:'application/javascript'}));
}
async function snapshot(page,name){
 const file=path.join(OUT,'kvl-teams-'+name+'.png');
 await page.screenshot({path:file,fullPage:true});
 const metrics=await page.evaluate(()=>({viewport:innerWidth,scrollWidth:document.documentElement.scrollWidth}));
 assert.ok(metrics.scrollWidth<=metrics.viewport+2,name+' horizontal overflow: '+JSON.stringify(metrics));
 return {file:path.basename(file),overflow:metrics.scrollWidth-metrics.viewport};
}

async function verifyDirectoryColumns(page,expectedColumns,mode){
 const data=await page.evaluate(()=>{
  const grid=document.querySelector('#ktdGrid');
  const cards=[...grid.querySelectorAll(':scope > .ktd-card')];
  const b=cards.slice(0,4).map(card=>{
   const r=card.getBoundingClientRect(),body=card.querySelector('.ktd-card-body'),logo=card.querySelector('.ktd-card-logo'),
         action=card.querySelector('.ktd-card-action'),name=card.querySelector('h3');
   return {top:r.top,left:r.left,width:r.width,height:r.height,
    display:getComputedStyle(body).display,flow:getComputedStyle(body).flexDirection,
    logoWidth:logo.getBoundingClientRect().width,logoHeight:logo.getBoundingClientRect().height,
    actionHeight:action.getBoundingClientRect().height,
    nameVisible:name.getBoundingClientRect().height>0,
    cardOverflow:card.scrollWidth-card.clientWidth};
  });
  return {viewport:innerWidth,cols:getComputedStyle(grid).gridTemplateColumns.split(' ').filter(Boolean).length,
   count:cards.length,boxes:b,scrollWidth:document.documentElement.scrollWidth};
 });
 assert.ok(data.count>expectedColumns,'Expected a multi-row directory: '+JSON.stringify(data));
 assert.equal(data.cols,expectedColumns,mode+' should use '+expectedColumns+' cards per row: '+JSON.stringify(data));
 assert.ok(data.boxes.slice(0,expectedColumns).every(x=>Math.abs(x.top-data.boxes[0].top)<2),
  mode+' first row not aligned: '+JSON.stringify(data));
 assert.ok(data.boxes[expectedColumns].top>data.boxes[0].top+30,
  mode+' first card on row two is not below row one: '+JSON.stringify(data));
 assert.ok(data.boxes.every(x=>x.nameVisible&&x.actionHeight>=43&&x.cardOverflow<=2),
  mode+' text, buttons or horizontal clipping: '+JSON.stringify(data));
 assert.ok(data.scrollWidth<=data.viewport+2,mode+' page-wide overflow: '+JSON.stringify(data));
 if(mode==='mobile'){
  assert.ok(data.boxes.every(x=>x.display==='flex'&&x.flow==='column'&&x.logoWidth>=x.width*.77&&x.logoHeight>=65),
   'Mobile cards must stack 60px+ logos over names and actions: '+JSON.stringify(data));
 }else{
  assert.ok(data.boxes.every(x=>x.display==='grid'&&x.logoWidth/x.width>=.28&&x.logoWidth/x.width<=.34),
   mode+' needs the original 31% logo column: '+JSON.stringify(data));
 }
 return data;
}
async function verifyHomeHero(page,expected){
 const details=await page.evaluate(async()=>{
  const hero=document.querySelector('.ktd-hero');
  const style=getComputedStyle(hero);
  const bg=style.backgroundImage;
  const match=bg.match(/url\(["']?([^"')]+)["']?\)/);
  if(!match)return {background:bg,loaded:false};
  const image=new Image();
  image.src=match[1];
  try{await image.decode()}catch{}
  return {
   asset:new URL(image.src).pathname,
   naturalWidth:image.naturalWidth,
   naturalHeight:image.naturalHeight,
   size:style.backgroundSize,
   position:style.backgroundPosition,
   minHeight:parseFloat(style.minHeight),
   headingColor:getComputedStyle(hero.querySelector('h1')).color,
   copyColor:getComputedStyle(hero.querySelector('p:last-child')).color,
   documentWidth:document.documentElement.scrollWidth,
   viewport:window.innerWidth
  };
 });
 assert.equal(details.asset,'/assets/img/home-hero/'+expected,'Hero must use the exact current Home asset: '+JSON.stringify(details));
 assert.ok(details.naturalWidth>100&&details.naturalHeight>100,'Home HERO image must decode: '+JSON.stringify(details));
 assert.equal(details.size,'cover','Keep the Home hero crop rule');
 assert.equal(details.headingColor,'rgb(255, 255, 255)','Dark Home image requires white heading text');
 assert.ok(details.documentWidth<=details.viewport+2,'Team Finder hero cannot cause page overflow');
 return details;
}
async function verifyRosterType(page,league){
 const selectors=league==='vleague'
  ? {head:'.kvlrv2-head',row:'.kvlrv2-row',name:'.kvlrv2-name strong',number:'.kvlrv2-number',dob:'.kvlrv2-dob',pos:'.kvlrv2-pos',height:'.kvlrv2-height',nationality:'.kvl-rs-nationality',vb:'.kvl-rs-vb-cell',pane:'.kvlrv2-list',detail:'.kvlrv2-detail'}
  : {head:'.kvl-lr-head',row:'.kvl-lr-row',name:'.kvl-lr-name strong',number:'.kvl-lr-no',dob:'.kvl-lr-dob',pos:'.kvl-lr-position',height:'.kvl-lr-height',nationality:'.kvl-lr-nationality',vb:'.kvl-lr-vb a',pane:'.kvl-lr-table',detail:'.kvl-lr-detail'};
 const m=await page.evaluate(s=>{
  const el=k=>document.querySelector(s[k]);
  const sizes=Object.fromEntries(['head','row','name','number','dob','pos','height','nationality','vb'].map(k=>[k,parseFloat(getComputedStyle(el(k)).fontSize)]));
  const pane=el('pane'),detail=el('detail');
  const styles={...Object.fromEntries(['head','row','name','number','dob','pos','height','nationality','vb'].map(k=>[k,getComputedStyle(el(k))])),filter:getComputedStyle(document.querySelector(s.row.startsWith('.kvlrv2')?'.kvlrv2-filters button':'.kvl-lr-controls button'))};
  const weights=Object.fromEntries(Object.entries(styles).map(([k,v])=>[k,v.fontWeight]));
  const families=Object.fromEntries(Object.entries(styles).map(([k,v])=>[k,v.fontFamily]));
  const siteFamily=getComputedStyle(document.body).fontFamily;
  return {sizes,weights,families,siteFamily,viewport:innerWidth,documentWidth:document.documentElement.scrollWidth,paneWidth:pane.clientWidth,paneScroll:pane.scrollWidth,side:detail.getBoundingClientRect().left>=pane.getBoundingClientRect().right-1};
 },selectors);
 assert.ok(m.documentWidth<=m.viewport+2,league+' roster must not overflow the page: '+JSON.stringify(m));
 for(const [key,value] of Object.entries(m.families))assert.equal(value,m.siteFamily,league+' '+key+' font family');
 assert.deepEqual(m.weights,{head:'800',row:'400',name:'800',number:'800',dob:'400',pos:'800',height:'400',nationality:'700',vb:'800',filter:'800'},league+' actual semantic font weights');
 if(m.viewport>=821){
  for(const [key,size] of Object.entries(m.sizes))assert.equal(size,key==='name'?20:17,league+' '+key+' must retain readable type: '+JSON.stringify(m));
  assert.ok(m.paneScroll<=m.paneWidth+2,league+' full-width table without horizontal scroll: '+JSON.stringify(m));
  const fit=await page.evaluate(s=>{
   const pane=document.querySelector(s.pane),bounds=pane.getBoundingClientRect();
   return [...document.querySelectorAll(s.row)].every(row=>[...row.children].filter(e=>getComputedStyle(e).display!=='none').every(e=>{const r=e.getBoundingClientRect();return r.left>=bounds.left-2&&r.right<=bounds.right+2&&e.scrollWidth<=e.clientWidth+2}));
  },selectors);
  assert.ok(fit,league+' every visible roster field must fit');
 }else{
  assert.ok(m.sizes.name>=11.5&&m.sizes.row>=11,league+' mobile font must not shrink below the prior roster');
  assert.ok(m.paneScroll<=m.paneWidth+2,league+' mobile roster must fit without horizontal scrolling');
 }
 return m;
}

async function verifyKEPMetadata(browser){
 const registration='**/data/kovo/official-notices/2026-27/draft_registration_bridge.json';
 const education='**/data/draft-applicants/2026-27/education-v1.json';
 const expected=[
  ['한재원',20,'인하사대부고','','2라운드 3순위'],
  ['여광우',55,'송산고','인하대','1라운드 5순위'],
  ['옹민혁',14,'광주전자공고','경일대','수련선수 지명'],
  ['이율리',15,'영생고','중부대','수련선수 지명']
 ];
 for(const width of [1440,390]){
  const page=await browser.newPage({viewport:{width,height:900}});
  try{
   await intercept(page);
   let regCalls=0,eduCalls=0;
   await page.route(registration,route=>++regCalls===1?route.fulfill({status:503,body:'temporary test failure'}):route.fallback());
   await page.route(education,route=>++eduCalls===1?route.fulfill({status:503,body:'temporary test failure'}):route.fallback());
   await page.goto(BASE+'/teams.html?category=pro&gender=men&team=KEP',{waitUntil:'domcontentloaded',timeout:30000});
   await page.locator('.kvlrv2').waitFor({timeout:30000});
   assert.equal(regCalls,2);assert.equal(eduCalls,2);
   assert.equal(await page.locator('.kvl-rs-metadata-warning').count(),0);
   assert.equal(await page.locator('[data-filter="rookie"]').innerText(),'신인 등록 4');
   for(const [name,no,high,university,pick] of expected){
    await closeProPopup(page);
    await page.locator('[data-choice="'+no+'/'+name+'"] .kvlrv2-name').click();
    const detail=page.locator('.kvlrv2-detail');
    assert.equal(await detail.locator('.kvl-cpp-name h3').innerText(),name);
    if(high)assert.ok((await detail.locator('.kvlrv2-schools').innerText()).includes(high),name+' high school');
    if(university)assert.ok((await detail.locator('.kvlrv2-schools').innerText()).includes(university),name+' university');
    if(!high&&!university)assert.equal(await detail.locator('.kvlrv2-schools').count(),0);
    assert.ok((await detail.locator('.kvlrv2-pick').innerText()).includes(pick),name+' draft selection');
   }
   await closeProPopup(page);
   await page.locator('[data-choice="15/이율리"] .kvlrv2-name').click();
   assert.match(await page.locator('.kvlrv2-detail').innerText(),/2000-09-14/);
   await closeProPopup(page);
   await page.locator('[data-choice="1/서재덕"] .kvlrv2-name').click();
   assert.match(await page.locator('.kvlrv2-career-draft').innerText(),/2011-12 KOVO 신인드래프트/);
   assert.match(await page.locator('.kvlrv2-career-draft').innerText(),/1라운드 2순위/);
   assert.match(await page.locator('.kvlrv2-schools').innerText(),/성균관대/);
   report.scenarios.push({case:'KEP '+width+'px: temporary reviewed source failure retries; 4 draft/4 school profiles preserved',result:'PASS',...(await snapshot(page,'kep-metadata-'+width))});
  }finally{await page.close()}
 }
 for(const source of ['registration','education']){
  const page=await browser.newPage({viewport:{width:1440,height:900}});
  try{
   await intercept(page);let calls=0;
   await page.route(source==='registration'?registration:education,route=>++calls<=2?route.fulfill({status:503,body:'two failed test attempts'}):route.fallback());
   await page.goto(BASE+'/teams.html?category=pro&gender=men&team=KEP',{waitUntil:'domcontentloaded',timeout:30000});
   await page.locator('.kvlrv2').waitFor({timeout:30000});
   await page.locator('.kvl-rs-metadata-warning').waitFor();
   assert.equal(await page.locator('.kvlrv2-row').count(),men.KEP.players.length);
   if(source==='education'){
    await closeProPopup(page);
    await page.locator('[data-choice="20/한재원"] .kvlrv2-name').click();
    assert.match(await page.locator('.kvlrv2-pick').innerText(),/2라운드 3순위/);
    assert.match(await page.locator('.kvlrv2-schools').innerText(),/인하사대부고/); // Independent reviewed club profile fallback
   }
   await closeProPopup(page);
   await page.locator('[data-kvl-rs-metadata-retry]').click();
   await page.locator('.kvlrv2').waitFor({timeout:30000});
   assert.equal(await page.locator('.kvl-rs-metadata-warning').count(),0);
   await closeProPopup(page);
   await page.locator('[data-choice="20/한재원"] .kvlrv2-name').click();
   assert.match(await page.locator('.kvlrv2-schools').innerText(),/인하사대부고/);
   assert.match(await page.locator('.kvlrv2-pick').innerText(),/2라운드 3순위/);
   report.scenarios.push({case:'KEP '+source+' unavailable: explicit warning and successful manual recovery',result:'PASS'});
  }finally{await page.close()}
 }
}
async function verifyLeagueImports(page,width){
 const grid=page.locator('#ktdGrid'),team=page.locator('#ktdRosterHost');
 const cases=[['sv','men',49],['cvl','men',11],['vleague','men',16],['vleague','women',14]];
 for(const [league,gender,count] of cases){
  await page.goto(BASE+'/teams.html?category=pro&players=foreign&league='+league+'&gender='+gender);
  const domestic=league==='vleague',row=domestic?'.kvlrv2-row':'.kvl-lr-row';
  const rows=grid.locator(row);await rows.first().waitFor();
  assert.equal(await rows.count(),count);
  const evidence=await verifyRosterScrollChain(page,{
   selector:'.ktd-import-roster '+(domestic?'.kvlrv2-players':'.kvl-lr-table'),input:width>820?'wheel':'touch'
  });
  report.scenarios.push({case:league+' '+gender+' league import scroll at '+width+'px',result:'PASS',evidence});
  const first=rows.first(),name=await first.locator('strong').innerText();
  const club=await first.locator('[data-import-team]').innerText();
  const cells=el=>el.evaluate(r=>Array.from(r.children,cell=>{
   const copy=cell.cloneNode(true);copy.querySelector('[data-import-team]')?.remove();return copy.textContent;
  }));
  const expected=await cells(first);
  await first.locator('strong').click();
  const detail=grid.locator(domestic?'[data-detail]':'[data-kvl-lr-detail]');
  await detail.waitFor();assert.ok((await detail.innerText()).includes(club));
  if(width>820)await grid.locator('dialog[open]').press('Escape');
  await first.locator('[data-import-team]').click();
  const same=team.locator(row).filter({has:page.getByText(name,{exact:true})}).first();
  await same.waitFor();assert.deepEqual(await cells(same),expected);
  await page.locator('#ktdCloseRoster').click();
  await grid.locator(domestic?'[data-rs-pos="OH"]':'[data-kvl-lr-pos="OH"]').click();
  assert.ok(await rows.count()>0&&await rows.count()<count);
  await page.locator('#ktdSearch').fill('no-matching-player');assert.equal(await rows.count(),0);
 }
 await page.goto(BASE+'/teams.html?category=pro&league=cvl&gender=men&team=CVL13');
 const wang=team.locator('.kvl-lr-row').filter({has:page.getByText('왕빈',{exact:true})});
 await wang.waitFor();assert.equal(await wang.locator('.kvl-lr-no').innerText(),'#15');
 assert.ok((await wang.innerText()).includes('삼성화재 #23'));
 await wang.locator('strong').click();
 const note=team.locator('[data-kvl-lr-detail] .ktd-club-note');
 await note.waitFor();assert.ok((await note.innerText()).includes('저장 전더 #15'));
 assert.equal(await note.locator('a').last().getAttribute('href'),'https://kovo.co.kr/news/official-notices/157636');
 report.scenarios.push({case:'League imports share team rows and profiles; Wang Bin registration note at '+width+'px',result:'PASS'});
}
async function main(){
 const browser=await chromium.launch({headless:true});
 try{
  const page=await browser.newPage({viewport:{width:1440,height:900}});
  await intercept(page);
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.goto(BASE+'/teams.html',{waitUntil:'domcontentloaded',timeout:30000});
  await page.locator('.ktd-card').first().waitFor({timeout:30000});
  const desktopHero=await verifyHomeHero(page,'kvl-home-hero-pc-v01.webp');
  assert.ok(desktopHero.minHeight>=318,'Home-sized desktop hero height retained');
  report.scenarios.push({case:'Desktop 1440 Team Finder HERO matches Home PC image',result:'PASS',details:desktopHero});
  assert.equal(await page.locator('.ktd-card').count(),7);
  report.scenarios.push({case:'Wide PC 1440px: 3 horizontal team cards per row',result:'PASS',
   layout:await verifyDirectoryColumns(page,3,'wide PC')});
  assert.match(await page.locator('#ktdSummary').innerText(),new RegExp(sum(men)+'명'));
  assert.equal(await page.locator('[data-ktd-category="pro"]').getAttribute('aria-pressed'),'true');
  const first=page.locator('.ktd-card').first();
  const logoFraction=await first.evaluate(el=>{
   const width=el.querySelector('.ktd-card-body').getBoundingClientRect().width;
   const logo=el.querySelector('.ktd-card-logo').getBoundingClientRect().width;
   return logo/width;
  });
  assert.ok(logoFraction>=.29&&logoFraction<=.33,'approved one-third logo column');
  const okCard=page.locator('.ktd-card').filter({hasText:'OK저축은행'}).first();
  assert.match(await okCard.innerText(),/감독대행\s*:\s*김재헌/,'Show official acting role instead of former head coach');
  assert.doesNotMatch(await okCard.innerText(),/신영철/,'Do not label resigned coach as current');
  await okCard.locator('.ktd-card-logo').click();
  await page.waitForURL(u=>u.searchParams.get('team')==='OKF');
  await page.locator('.kvlrv2').waitFor({timeout:30000});
  assert.equal(await page.locator('.kvlrv2-row').count(),men.OKF.players.length);
  await verifyRosterType(page,'vleague');
  assert.deepEqual(await page.locator('.kvlrv2-head > span').allTextContents(),['NO.','선수명','생년월일','POS','신장','국적','Volleybox']);
  assert.equal(await page.locator('[data-rs-pos]').count(),6);
  await page.locator('[data-filter="foreign"]').click();
  assert.ok((await page.locator('.kvlrv2-row .kvl-rs-nationality').allTextContents()).every(x=>x!=='대한민국'&&x!=='미확인'));
  await page.locator('[data-filter="all"]').click();
  await page.locator('[data-rs-pos="OH"]').click();
  assert.ok((await page.locator('.kvlrv2-row .kvlrv2-pos').allTextContents()).every(x=>x.includes('OH')));
  await page.locator('[data-rs-pos="all"]').click();
  report.scenarios.push({case:'Domestic PC common popup controls',result:'PASS',...(await verifyProPopup(page,'vleague',page.locator('.kvlrv2-row').filter({hasText:'윤경'}).first()))});
  await page.locator('.kvlrv2-row').filter({hasText:'윤경'}).first().click();
  assert.match(await page.locator('.kvlrv2-detail').innerText(),/남성고/);
  assert.match(await page.locator('.kvlrv2-detail').innerText(),/인하대/);
  report.scenarios.push({case:'Pro MEN seven current clubs and 2026-27 verified roster',count:sum(men),result:'PASS',...(await snapshot(page,'men-1440'))});
  const link=page.locator('.kvlrv2-row').filter({hasText:'윤경'}).first().locator('.kvlrv2-name-link');
  assert.equal(await link.count(),1);
  await closeProPopup(page);
  await link.click();
   assert.ok(await page.locator('.kvlrv2-detail').isVisible());
   await page.locator('.kvlrv2-detail .kvlrv2-profile-link').click();
  await page.locator('.pd-title').waitFor({timeout:30000});
  assert.equal((await page.locator('.pd-title').innerText()).trim(),'윤경');
  assert.match(await page.locator('#playerArea').innerText(),/OK저축은행/);
  report.scenarios.push({case:'verified direct player-name → existing KVL profile',result:'PASS'});
  await page.goto(BASE+'/teams.html?category=pro&gender=men&league=sv&season=2026-27',{waitUntil:'domcontentloaded',timeout:30000});
  await page.locator('.ktd-card').first().waitFor({timeout:30000});
  assert.equal(await page.locator('[data-ktd-pro-league="sv"]').getAttribute('aria-pressed'),'true');
  assert.equal(await page.locator('#ktdProSeasonSelect').inputValue(),'2026-27');
  assert.equal(await page.locator('.ktd-card').count(),12);
  assert.match(await page.locator('#ktdSummary').innerText(),/12개 구단 · 등록 선수 211명/);
  assert.equal(await page.locator('img.ktd-team-logo-image').count(),12);
  const svLogoState=await page.locator('img.ktd-team-logo-image').evaluateAll(async imgs=>Promise.all(imgs.map(async img=>{
   img.loading='eager';try{await img.decode()}catch{}
   return {src:img.src,loaded:img.naturalWidth>0&&img.naturalHeight>0,hidden:img.hidden,fallbackHidden:img.nextElementSibling?.matches('.ktd-team-logo-fallback[hidden]')&&getComputedStyle(img.nextElementSibling).display==='none'};
  })));
  assert.ok(svLogoState.every(x=>x.loaded&&!x.hidden&&x.fallbackHidden),'SV.LEAGUE official logos must load in browser QA: '+JSON.stringify(svLogoState.filter(x=>!x.loaded||x.hidden||!x.fallbackHidden)));
  const failureState=await page.locator('img.ktd-team-logo-image').first().evaluate(img=>{
   const fallback=img.nextElementSibling;
   img.dispatchEvent(new Event('error'));
   const state={imageHidden:getComputedStyle(img).display==='none',fallbackVisible:!fallback.hidden&&getComputedStyle(fallback).display!=='none'};
   img.hidden=false;fallback.hidden=true;
   return state;
  });
  assert.deepEqual(failureState,{imageHidden:true,fallbackVisible:true},'Only the monogram should display on logo failure');
  const jtekt=page.locator('.ktd-card').filter({hasText:'JTEKT 아이치'}).first();
  await jtekt.locator('.ktd-card-copy h3').click();
  await page.waitForURL(u=>u.searchParams.get('team')==='JTEKT');
  await page.locator('[data-kvl-pro-league-roster]').waitFor({timeout:30000});
  assert.equal(await page.locator('.kvl-lr-team-logo img').count(),1);
  assert.equal(await page.locator('.kvl-lr-team-logo img').evaluate(async img=>{try{await img.decode()}catch{}return img.naturalWidth>0&&img.naturalHeight>0}),true);
  assert.equal(await page.locator('.kvl-lr-row').count(),16);
  const defalco=page.locator('.kvl-lr-row').filter({hasText:'토리 디팔코'}).first();
  assert.equal(await page.locator('.kvl-lr-name-button').count(),16);
  assert.ok((await page.locator('.kvl-lr-name-button').allTextContents()).every(x=>/[가-힣]/.test(x)));
  assert.doesNotMatch(await defalco.innerText(),/Torey Defalco/i);
  const flagState=await page.locator('.kvl-lr-row .kvl-lr-flag-image').evaluateAll(async imgs=>Promise.all(imgs.map(async img=>{try{await img.decode()}catch{}return img.naturalWidth>0&&img.naturalHeight>0})));
  assert.equal(flagState.length,16);assert.ok(flagState.every(Boolean));
  assert.match(await defalco.locator('.kvl-lr-flag-image').getAttribute('src'),/\/us\.svg$/);
  report.scenarios.push({case:'SV PC common popup controls',result:'PASS',...(await verifyProPopup(page,'sv',defalco))});
  await defalco.locator('.kvl-lr-name-button').click();
  await verifyRosterType(page,'sv');
  assert.equal(await page.locator('[data-kvl-lr-detail] .kvl-lr-flag-image').evaluate(async img=>{try{await img.decode()}catch{}return img.naturalWidth>0}),true);
  assert.match(await page.locator('[data-kvl-lr-detail]').innerText(),/Torey Defalco/i);
  if(await page.evaluate(()=>innerWidth>=821))assert.ok(await page.locator('.kvl-roster-profile-dialog').evaluate(el=>el.matches(':modal')));
  else assert.ok(await page.locator('.kvl-rs-columns > .kvl-lr-detail:not([hidden])').isVisible());
  await page.locator('[data-kvl-lr-close]').click();
  assert.equal(await page.locator('[data-kvl-lr-detail]').isVisible(),false);
  assert.match(await defalco.innerText(),/미국/);
  assert.equal(await defalco.locator('.kvl-lr-vb a').getAttribute('href'),'https://volleybox.net/torey-defalco-p2330');
  await page.locator('[data-kvl-lr-nat="foreign"]').click();
  assert.equal(await page.locator('.kvl-lr-row').count(),3);
  await page.locator('[data-kvl-lr-pos="OH"]').click();
  assert.equal(await page.locator('.kvl-lr-row').count(),1);
  assert.match(await page.locator('.kvl-lr-row').innerText(),/토리 디팔코/);
  report.scenarios.push({case:'SV.LEAGUE 2026-27 JTEKT nationality / foreign / position filters',result:'PASS',...(await snapshot(page,'sv-jtekt-1440'))});
  await page.locator('#ktdCloseRoster').click();
  const tokyo=page.locator('.ktd-card').filter({hasText:'도쿄 GB'}).first();
  await tokyo.locator('[data-ktd-roster]').press('Enter');
  await page.waitForURL(u=>u.searchParams.get('team')==='TOKYO');
  await page.locator('[data-kvl-pro-league-roster]').waitFor({timeout:30000});
  assert.equal(await page.locator('.kvl-lr-row').count(),20);
  assert.equal(await page.locator('.kvl-lr-recheck').count(),4,'Tokyo source conflicts stay visibly marked instead of silently resolved');
  report.scenarios.push({case:'SV.LEAGUE source conflicts remain explicit RECHECK badges',result:'PASS'});
  await page.goto(BASE+'/teams.html?category=pro&gender=women',{waitUntil:'domcontentloaded',timeout:30000});
  await page.locator('.ktd-card').first().waitFor({timeout:30000});
  assert.equal(await page.locator('.ktd-card').count(),7);
  assert.match(await page.locator('#ktdSummary').innerText(),new RegExp(sum(women)+'명'));
  const road=page.locator('.ktd-card').filter({hasText:'한국도로공사'}).first();
  assert.match(await road.innerText(),/김영래/);
  const rsp=page.locator('.ktd-card').filter({hasText:'정관장'}).first();
  await rsp.locator('.ktd-card-meta').first().click();
  await page.waitForURL(u=>u.searchParams.get('team')==='RSP');
  await page.locator('.kvlrv2').waitFor({timeout:30000});
  assert.equal(await page.locator('.kvlrv2-row').count(),women.RSP.players.length);
  await verifyRosterType(page,'vleague');
  const kim=page.locator('.kvlrv2-row').filter({hasText:'김아중'}).first();
  await kim.click();
  assert.match(await page.locator('.kvlrv2-detail').innerText(),/청수고/);
  assert.equal(await page.locator('.kvlrv2-school-grid>div').count(),1);
  assert.equal(await kim.locator('.kvlrv2-name-link').count(),0,'unverified player must not link to guessed ID');
  report.scenarios.push({case:'Pro WOMEN seven current clubs and unverified ID protection',count:sum(women),result:'PASS',...(await snapshot(page,'women-1440'))});
  await closeProPopup(page);
  // Preserve two horizontal cards on medium PC/tablet rather than shrinking into three columns.
  const mid=await browser.newPage({viewport:{width:1024,height:850}});
  await intercept(mid);
  await mid.goto(BASE+'/teams.html?category=pro&gender=men',{waitUntil:'domcontentloaded',timeout:30000});
  await mid.locator('.ktd-card').first().waitFor({timeout:30000});
  report.scenarios.push({case:'Medium PC 1024px: 2 horizontal team cards per row',result:'PASS',
   layout:await verifyDirectoryColumns(mid,2,'medium PC')});
  await mid.close();
  await page.locator('[data-ktd-category="university"]').click();
  await page.locator('.ktd-card').first().waitFor({timeout:30000});
  assert.equal(await page.locator('.ktd-card').count(),6,'women university team directory');
  assert.ok((await page.locator('.ktd-card').first().locator('a.ktd-card-action').getAttribute('href')).includes('university-league-women-2026'));
  await page.locator('[data-ktd-gender="men"]').click();
  await page.locator('.ktd-card').first().waitFor({timeout:30000});
  assert.equal(await page.locator('.ktd-card').count(),15,'men university directory');
  report.scenarios.push({case:'KUSF university male 15 / female 6 snapshots linked',result:'PASS'});
  await page.locator('[data-ktd-category="high"]').click();
  await page.locator('.ktd-card').first().waitFor({timeout:30000});
  assert.ok(await page.locator('.ktd-card').count()>=12);
  assert.match(await page.locator('#ktdSourceNote').innerText(),/대회 참가팀 목록/);
  await page.locator('[data-ktd-category="middle"]').click();
  await page.locator('.ktd-card').first().waitFor({timeout:30000});
  assert.ok(await page.locator('.ktd-card').count()>=12);
  report.scenarios.push({case:'School high and middle 2026 official competition participants linked',result:'PASS'});
  await page.locator('[data-ktd-category="national"]').click();
  await page.locator('.ktd-card').first().waitFor({timeout:30000});
  assert.equal(await page.locator('.ktd-card').count(),3);
  assert.equal(await page.locator('[data-ktd-gender="men"]').isVisible(),false);
  assert.match(await page.locator('.ktd-grid').innerText().catch(()=>page.locator('#ktdGrid').innerText()),/대한민국 여자대표팀/);
  await page.locator('[data-ktd-category="international"]').click();
  await page.locator('.ktd-card').first().waitFor({timeout:30000});
  assert.equal(await page.locator('.ktd-card').count(),40,'40-country international directory must be preserved');
  report.scenarios.push({case:'International 40 flag cards share the wide-PC 3-column layout',result:'PASS',
   layout:await verifyDirectoryColumns(page,3,'wide PC')});
  report.scenarios.push({case:'National/international routes actionable and gender buttons hidden',result:'PASS'});
  await page.locator('[data-ktd-category="pro"]').click();
  await page.locator('.ktd-card').first().waitFor({timeout:30000});
  await page.locator('#ktdSearch').fill('OK저축은행');
  assert.equal(await page.locator('.ktd-card').count(),1);
  await page.locator('#ktdSearch').fill('');
  assert.equal(await page.locator('.ktd-card').count(),7);
  await page.locator('#ktdRefresh').click();
  await page.locator('.ktd-card').first().waitFor({timeout:30000});
  assert.equal(await page.locator('.ktd-card').count(),7);
  assert.deepEqual(errors,[],'desktop JS page errors');
  await page.close();
  for(const width of [390,360]){
   const mobile=await browser.newPage({viewport:{width,height:820},hasTouch:true});
   await intercept(mobile);
   const mobileErrors=[];mobile.on('pageerror',e=>mobileErrors.push(e.message));
   await mobile.goto(BASE+'/teams.html?category=pro&gender=men',{waitUntil:'domcontentloaded',timeout:30000});
   await mobile.locator('.ktd-card').first().waitFor({timeout:30000});
   const mobileHero=await verifyHomeHero(mobile,'kvl-home-hero-mobile-v01.webp');
   assert.ok(mobileHero.minHeight>=264,'Home-sized mobile hero height retained');
   report.scenarios.push({case:'Mobile '+width+' Team Finder HERO matches Home mobile image',result:'PASS',details:mobileHero});
   assert.equal(await mobile.locator('.ktd-card').count(),7);
   report.scenarios.push({case:'Mobile '+width+'px: 2 vertically-stacked team cards in a row',result:'PASS',
    layout:await verifyDirectoryColumns(mobile,2,'mobile')});
   const summary=await mobile.locator('#ktdSummary').innerText();
   assert.match(summary,/등록 선수/);
   await mobile.locator('.ktd-card').filter({hasText:'OK저축은행'}).first().locator('.ktd-card-logo').tap();
   await mobile.waitForURL(u=>u.searchParams.get('team')==='OKF');
   await mobile.locator('.kvlrv2').waitFor({timeout:30000});
   await mobile.locator('.kvlrv2-row').filter({hasText:'윤경'}).first().click();
   await verifyRosterType(mobile,'vleague');
   assert.ok(await mobile.locator('.kvlrv2-columns > .kvlrv2-detail').isVisible(),'Mobile domestic inline detail remains');
   assert.equal(await mobile.locator('.kvl-roster-profile-dialog').evaluate(el=>el.open),false);
   const result=await snapshot(mobile,'men-'+width);
   await mobile.goto(BASE+'/teams.html?category=pro&gender=men&league=sv&season=2026-27',{waitUntil:'domcontentloaded',timeout:30000});
   await mobile.locator('.ktd-card').first().waitFor({timeout:30000});
   assert.equal(await mobile.locator('.ktd-card').count(),12);
   assert.equal(await mobile.locator('img.ktd-team-logo-image').count(),12);
   const mobileLogoState=await mobile.locator('img.ktd-team-logo-image').evaluateAll(async imgs=>Promise.all(imgs.map(async img=>{
    img.loading='eager';try{await img.decode()}catch{}
    return {src:img.src,loaded:img.naturalWidth>0&&img.naturalHeight>0,hidden:img.hidden,fallbackHidden:img.nextElementSibling?.matches('.ktd-team-logo-fallback[hidden]')&&getComputedStyle(img.nextElementSibling).display==='none'};
   })));
   assert.ok(mobileLogoState.every(x=>x.loaded&&!x.hidden&&x.fallbackHidden),'Mobile SV.LEAGUE logos must load: '+JSON.stringify(mobileLogoState.filter(x=>!x.loaded||x.hidden||!x.fallbackHidden)));
   await mobile.locator('.ktd-card').filter({hasText:'JTEKT 아이치'}).first().locator('.ktd-card-copy h3').tap();
   await mobile.waitForURL(u=>u.searchParams.get('team')==='JTEKT');
   await mobile.locator('[data-kvl-pro-league-roster]').waitFor({timeout:30000});
   assert.equal(await mobile.locator('.kvl-lr-team-logo img').count(),1);
   assert.equal(await mobile.locator('.kvl-lr-row').count(),16);
   await verifyRosterType(mobile,'sv');
   await mobile.locator('.kvl-lr-row').filter({hasText:'토리 디팔코'}).first().locator('.kvl-lr-name-button').click();
   assert.ok(await mobile.locator('.kvl-rs-columns > .kvl-lr-detail').isVisible(),'Mobile SV inline detail remains');
   await mobile.locator('[data-kvl-lr-close]').click();
   const mobileFlags=await mobile.locator('.kvl-lr-row .kvl-lr-flag-image').evaluateAll(async imgs=>Promise.all(imgs.map(async img=>{try{await img.decode()}catch{}return img.naturalWidth>0})));
   assert.equal(mobileFlags.length,16);assert.ok(mobileFlags.every(Boolean));
   assert.match(await mobile.locator('.kvl-lr-row').filter({hasText:'토리 디팔코'}).first().innerText(),/미국/);
   report.scenarios.push({case:'Mobile '+width+'px SV.LEAGUE season roster keeps nationality and direct VB',result:'PASS',...(await snapshot(mobile,'sv-jtekt-'+width))});
   await mobile.goto(BASE+'/teams.html?category=international&gender=men',{waitUntil:'domcontentloaded',timeout:30000});
   await mobile.locator('.ktd-country-card').first().waitFor({timeout:30000});
   assert.equal(await mobile.locator('.ktd-country-card').count(),40);
   report.scenarios.push({case:'Mobile '+width+'px: country/flag cards also form two columns',result:'PASS',
    layout:await verifyDirectoryColumns(mobile,2,'mobile')});
   assert.deepEqual(mobileErrors,[]);
   report.scenarios.push({case:'Mobile '+width+'px directory and shared roster',result:'PASS',...result});
   await mobile.close();
  }
  for(const width of [900,821]){
   for(const [league,url,rowSelector,name] of [['vleague','category=pro&gender=men&team=KEP','.kvlrv2-row','서재덕'],['sv','category=pro&gender=men&league=sv&team=JTEKT&season=2026-27','.kvl-lr-row','토리 디팔코']]){
    const small=await browser.newPage({viewport:{width,height:900}});
    try{
     await intercept(small);
     await small.goto(BASE+'/teams.html?'+url,{waitUntil:'domcontentloaded',timeout:30000});
     await small.locator(rowSelector).first().waitFor({timeout:30000});
     await verifyRosterType(small,league);
     report.scenarios.push({case:league+' '+width+'px full-width common popup',result:'PASS',...(await verifyProPopup(small,league,small.locator(rowSelector).filter({hasText:name}).first()))});
    }finally{await small.close()}
   }
  }
  // A team card with a normal link follows that same link from its body.
  const linked=await browser.newPage({viewport:{width:1440,height:900}});
  try{
   await intercept(linked);
   await linked.goto(BASE+'/teams.html?category=university&gender=women',{waitUntil:'domcontentloaded',timeout:30000});
   const card=linked.locator('.ktd-card').first();
   await card.waitFor();
   const href=await card.locator('a.ktd-card-action').getAttribute('href');
   await card.locator('h3').click();
   await linked.waitForURL(new URL(href,BASE+'/').href);
   report.scenarios.push({case:'University card body follows original team link',result:'PASS'});
  }finally{await linked.close()}
  await verifyKEPMetadata(browser);
  // Native touch tests on the actual candidate page and its existing data.
  for(const [gender,team,width] of [['men','KEP',390],['women','RSP',360]]){
   const touch=await browser.newPage({viewport:{width,height:820},deviceScaleFactor:1,isMobile:true,hasTouch:true});
   try{
    await intercept(touch);
    await touch.goto(BASE+'/teams.html?category=pro&gender='+gender+'&team='+team,{waitUntil:'domcontentloaded',timeout:30000});
    const evidence=await verifyRosterScrollChain(touch);
    report.scenarios.push({case:'Native mobile roster swipe chain '+gender+' '+width+'px',result:'PASS',evidence});
   }finally{await touch.close();}
  }
  const desktop=await browser.newPage({viewport:{width:1440,height:900}});
  try{
   await intercept(desktop);
   await desktop.goto(BASE+'/teams.html?category=pro&gender=men&team=KEP',{waitUntil:'domcontentloaded',timeout:30000});
   await desktop.locator('.kvlrv2-players .kvlrv2-row').first().waitFor();
   report.scenarios.push({case:'Desktop roster scroll containment retained',result:'PASS',evidence:await verifyDesktopRosterContainment(desktop)});
  }finally{await desktop.close();}
  for(const width of [1440,390]){
   const page=await browser.newPage({viewport:{width,height:850},isMobile:width<=820,hasTouch:width<=820});
   try{await intercept(page);await verifyLeagueImports(page,width)}finally{await page.close()}
  }
  report.status='PASS';
  fs.writeFileSync(reportPath,JSON.stringify(report,null,2));
  console.log(JSON.stringify(report,null,2));
 }catch(error){
  report.status='FAIL';report.error=String(error.stack||error);
  fs.writeFileSync(reportPath,JSON.stringify(report,null,2));
  console.error(report.error);process.exitCode=1;
 }finally{await browser.close()}
}
main();
