const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs');
(async()=>{
 const browser=await chromium.launch();
 try {
 for(const width of [360,390,1180]){
 const page=await browser.newPage({viewport:{width,height:800}});
 const unexpected=[];
 await page.route('**/*',async route=>{
   const {pathname,origin}=new URL(route.request().url());
   if(origin==='https://kvolleylab.com'&&['/prototypes/player-directory.html','/assets/js/player-directory-v1.mjs','/assets/js/kvl-supabase-browser-v1.mjs'].includes(pathname))
    return route.fulfill({contentType:pathname.endsWith('html')?'text/html; charset=utf-8':'text/javascript',body:fs.readFileSync('.'+pathname)});
   if(pathname==='/assets/vendor/supabase-js-2.84.0.mjs')return route.fulfill({contentType:'text/javascript',body:`
    export function createClient(){
      const p={id:'KVL-P-000001',name:'테스트선수',team:'시험대학교',jersey:'6',position:'S',season:'2026'};
      return {auth:{onAuthStateChange(cb){window.eventTest=cb;return {data:{subscription:{unsubscribe(){}}}}}},
      functions:{async invoke(name,{body}){if(name!=='player-directory')throw Error();
      return body.q==='비공개'?{error:{}}:{data:{players:[p]}}}}};
    }`});
   unexpected.push(pathname);return route.abort();
 });
 await page.goto('https://kvolleylab.com/prototypes/player-directory.html');
 const input=page.getByRole('searchbox');await input.fill('선수',{timeout:5000});await input.press('Enter');
 await page.getByRole('button',{name:/테스트선수/}).click({timeout:4000});
 await page.getByText(/#6/).waitFor({timeout:3000});
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth));
 await page.getByText('이전').click();await page.evaluate(()=>window.eventTest('SIGNED_OUT'));
 assert.equal(await page.locator('section').innerText(),'');
 await input.fill('비공개');await input.press('Enter');await page.getByText(/조회할 수 없습니다/).waitFor({timeout:3000});
 assert.deepEqual(unexpected,[]);console.log(width,'PASS');await page.close();
 }
 }finally{await browser.close()}
})().catch(e=>{console.error(e.message);process.exitCode=1});
