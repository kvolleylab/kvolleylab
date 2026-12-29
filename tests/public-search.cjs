// Run from repo root with playwright and robots-parser on NODE_PATH.
const fs = require('node:fs');
const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const {chromium} = require('playwright');
const site = 'https://kvolleylab.com';
const robots = require('robots-parser')(site+'/robots.txt',fs.readFileSync('robots.txt','utf8'));
const pages = ['/','/competition-calendar.html'];
const allowed = new Set([...pages,'/index.html']);
const files = execFileSync('git',['ls-files','-z'],{encoding:'utf8',maxBuffer:16000000})
  .split('\0').filter(f=>/\.(html?|xlsx?|csv|json)$/i.test(f));
assert.deepEqual(robots.getSitemaps(),[site+'/sitemap.xml']);
const calendar = new Set(['2026-competition-periods','2026-competition-genders','2026-domestic-competitions','verified-events'].map(x=>'/data/calendar/'+x+'.json'));
for (const agent of ['Googlebot','Yeti','Bingbot']) {
  for (const path of ['/',...files.map(f=>'/'+f)]) {
    assert.equal(robots.isAllowed(site+path,agent),allowed.has(path)||calendar.has(path),path);
  }
  assert.ok(robots.isAllowed(site+'/sitemap.xml',agent));
}
console.log('robots checked',files.length,'files per crawler');
(async()=>{
  const browser=await chromium.launch({executablePath:process.env.CHROMIUM});
  try {
    for (const width of [390,1440]) {
      const page=await browser.newPage({viewport:{width,height:900}});
      const plain=await browser.newPage({javaScriptEnabled:false,viewport:{width,height:900}});
      await plain.route('**/*',route=>route.request().url()===site+'/'?route.fulfill({path:'index.html'}):route.abort());
      await plain.goto(site+'/');
      const privateLinks='a[href*="players.html"],a[href*="teams.html"],a[href*="member-login.html"],a[href*="simulator.html"],a[href*="draft-hub.html"],a[href*="player-compare.html"],a[href*="pamphlet-archive.html"]';
      assert.equal(await plain.locator(privateLinks).count(),0);
      assert.match(await plain.locator('h1').innerText(),/배구 일정과 결과/);
      assert.ok(await plain.locator('a[href="/competition-calendar.html"]').count());
      await plain.close();
      const errors=[];
      page.on('pageerror',err=>errors.push(err.message));
      await page.route('**/*',route=>{
        const {origin,pathname}=new URL(route.request().url());
        if(origin!==site)return route.abort();
        const path=pathname==='/'?'index.html':pathname.slice(1);
        return fs.existsSync(path)&&fs.statSync(path).isFile()?route.fulfill({path}):route.fulfill({status:404,body:''});
      });
      const urls=await page.evaluate(xml=>Array.from(new DOMParser().parseFromString(xml,'application/xml').querySelectorAll('loc'),n=>n.textContent),fs.readFileSync('sitemap.xml','utf8'));
      assert.deepEqual(urls,pages.map(p=>site+p));
      for(const url of urls){
        await page.goto(url);
        assert.equal(await page.locator('link[rel=canonical]').getAttribute('href'),url);
        assert.equal(await page.locator('meta[name=robots]').getAttribute('content'),'index,follow');
        assert.equal(await page.locator('meta[content*="noindex"],.kvl-review-mode-badge').count(),0);
        assert.equal(JSON.parse(await page.locator('script[type="application/ld+json"]').textContent()).url,url);
        const sidebar=page.locator('#kvlGlobalSidebar');
        await sidebar.waitFor({state:'attached',timeout:5000});
        assert.deepEqual(await sidebar.locator('[data-group]').evaluateAll(nodes=>nodes.map(n=>n.dataset.group)),
          ['vleague','national','domestic','competition']);
        assert.equal(await sidebar.locator('.kvl-global-divider').count(),1);
        assert.equal(await sidebar.locator('a[href*="forms.gle"],a[href*="request.html"]').count(),0);
        if(width===390)await page.locator('.kvl-global-toggle').click({timeout:5000});
        const national=sidebar.locator('[data-group="national"] button');
        await national.click({timeout:5000});
        assert.equal(await national.getAttribute('aria-expanded'),'true');
        if(width===390)await page.keyboard.press('Escape');
        if(url===site+'/'){
          assert.ok(await page.locator('meta[name=naver-site-verification]').getAttribute('content'));
          await page.fill('#q','V-리그');
          await page.locator('#find-results a').first().waitFor({timeout:5000});
        }else{
          await page.waitForFunction(()=>document.querySelector('#competitionCalendar').innerText.length>60,null,{timeout:10000});
        }
      }
      assert.deepEqual(errors,[]);
      await page.goto(site+'/players.html');
      assert.match(await page.locator('meta[name=robots]').getAttribute('content'),/noindex/);
      assert.equal(await page.locator('html').getAttribute('data-site-mode'),'private-review');
      await page.waitForSelector('.kvl-member-gate');
      for(const path of ["simulator.html","pamphlet-archive.html","danyang-qualification-calculator.html"]){
        await page.goto(site+"/"+path);
        await page.waitForSelector(".kvl-member-gate",{timeout:5000});
      }
      assert.equal(await page.locator('.kvl-member-gate a[href*="login"]').count(),0);
      await page.route('**/kvl-supabase-browser-v1.mjs*',route=>route.fulfill({
        contentType:'text/javascript',body:`
          let active=true;
          export const supabase={
            auth:{
              getUser:async()=>({data:{user:active?{}:null}}),
              onAuthStateChange:fn=>window.addEventListener('testLogout',()=>{active=false;fn('SIGNED_OUT')})
            },
            functions:{invoke:async()=>({data:{access:true,role:location.search.slice(1)}})}
          };`
      }));
      for(const role of ['member','admin']){
        await page.goto(site+'/?'+role);
        await page.waitForFunction(()=>window.KVLMemberSession?.authenticated,null,{timeout:5000});
        await page.waitForSelector('.kvl-global-nav',{state:'attached'});
        const admin=role==='admin';
        const restricted='.kvl-global-nav [data-group="players"],.kvl-global-nav [data-group="tools"],.kvl-global-nav a[href*="forms.gle"]';
        assert.equal(await page.locator(restricted).count(),admin?3:0);
        assert.equal(await page.locator('.kvl-global-account').isVisible(),admin);
        assert.equal(await page.locator(privateLinks).count()>0,admin);
        assert.equal(await page.locator('.home-bar a:visible').count(),admin?4:2);
        await page.fill('#q','선수 검색');
        assert.equal(await page.locator('#find-results a').count(),admin?1:0);
        if(admin){
          await page.evaluate(()=>window.dispatchEvent(new Event('testLogout')));
          assert.equal(await page.locator(privateLinks).count(),0);
          assert.equal(await page.locator(restricted+',#find-results a,[data-admin-only]:visible,.kvl-admin-entry').count(),0);
        }
      }
      assert.deepEqual(errors,[]);
      await page.close();
      console.log(width,'public pages, search, calendar and player exclusion OK');
    }
  } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
