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
        if(url===site+'/'){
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
      await page.close();
      console.log(width,'public pages, search, calendar and player exclusion OK');
    }
  } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
