'use strict';
// Local tracked files only. No admin session, external requests or player data in logs.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require(process.env.KVL_PLAYWRIGHT_PATH||'playwright');
const root=path.resolve(__dirname,'..'),origin='https://kvolleylab.com';
const read=file=>fs.readFileSync(path.resolve(root,file),'utf8');
const countries=fs.readdirSync(root).filter(f=>f.endsWith('.html')&&read(f).includes('assets/js/player-linker.js'));
const international=JSON.parse(read('data/master/player_master_international_v1.json'));
const pro=JSON.parse(read('data/master/player_master_pro_vleague_2026_27_v1.json'));
const names=new Map([...international.map(p=>[p.system.player_id.replace('KVL-P-','KVL-I-'),p.identity.name_ko]),
                     ...pro.map(p=>[p.system.player_id,p.identity.name_ko])]);
async function chunks(list,size,fn){
 for(let i=0;i<list.length;i+=size)await Promise.all(list.slice(i,i+size).map(fn));
}
async function check(browser,width){
 const context=await browser.newContext({viewport:{width,height:850},serviceWorkers:'block'});
 try{
  await context.route('**/*',r=>{
   const u=new URL(r.request().url()),file=path.resolve(root,'.'+u.pathname);
   if(r.request().method()!=='GET'||u.origin!==origin||!file.startsWith(root+path.sep)||
      !fs.existsSync(file)||!fs.statSync(file).isFile())return r.abort();
   return r.fulfill({path:file});
  });
  const ids=[],errors=[];
  context.on('page',p=>p.on('pageerror',()=>errors.push('pageerror')));
  assert.equal(countries.length,18);
  let held=0;
  await chunks(countries,4,async file=>{
   const page=await context.newPage();
   await page.goto(origin+'/'+file,{waitUntil:'networkidle'});
   const withheld=page.locator('tr[data-profile-link="withheld"]');
   const size=await withheld.count(); held+=size;
   assert.equal(await withheld.locator('a[href*="player.html"]').count(),0);
   const links=await page.locator('tbody a.nt-player-link').evaluateAll(nodes=>nodes.map(n=>new URL(n.href).searchParams.get('id')));
   for(const id of links){
    assert.ok(names.has(id));
    assert.ok(id.startsWith(['canada.html','china.html'].includes(file)?'KVL-P-':'KVL-I-'));
    ids.push(id);
   }
   await page.close();
  });
  assert.equal(held,133);
  assert.equal(new Set(ids).size,48);
  assert.equal(ids.length,48);
  assert.equal(ids.filter(x=>x.startsWith('KVL-I-')).length,45);
  const targets=Array.from(new Set([...(width>500?ids:[ids.find(id=>id.startsWith('KVL-P-'))]),
    ...['349','367','381','386','283'].map(n=>'KVL-I-000'+n)]));
  await chunks([...targets,'KVL-I-000248','KVL-P-000248','KVL-P-000001'],4,async id=>{
   const page=await context.newPage();
   await page.goto(origin+'/player.html?id='+id);
   await page.waitForFunction(id=>window.KVL_PROFILE_CONTEXT?.id===id,id,{timeout:12000});
   if(names.has(id))assert.ok((await page.locator('#playerArea').innerText()).includes(names.get(id)));
   const event=page.locator('.pd-timeline-item');
   if(id.startsWith('KVL-I-')||id==='KVL-P-000001'){
    assert.equal(await event.count(),1);
    assert.match(await event.innerText(),/2026년 명단 기준/);
    if(id.startsWith('KVL-I-')){
     const label=await event.innerText();
     assert.match(label,/2026 VNL v25/);
     if(['349','367','381','386'].includes(id.slice(-3)))assert.match(label,/Reserve/);
     if(id==='KVL-I-000283'){
      assert.match(label,/엔트리 미확인/);
      assert.doesNotMatch(await page.locator('#playerArea').innerText(),/대표팀 · Active/);
     }
    }
   }else assert.equal(await event.count(),0);
   await page.close();
  });
  assert.equal(errors.length,0);
  console.log({width,links:ids.length,held,profiles:targets.length+3});
 }finally{await context.close()}
}
(async()=>{
 const browser=await chromium.launch({headless:true});
 try{for(const width of [1366,390])await check(browser,width)}
 finally{await browser.close()}
})().catch(e=>{console.error(e.name,e.message.slice(0,210),e.stack.split('\n').filter(x=>x.includes('lookup-timeline-browser')).join(' '));process.exitCode=1});
