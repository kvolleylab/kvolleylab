const fs=require('node:fs'),assert=require('node:assert/strict'),{chromium}=require('playwright');
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM});
 const site='https://kvolleylab.com';
 try{
  for(const width of [390,1440]){
   const page=await browser.newPage({viewport:{width,height:850}});
   let role='guest',deliveries=0;
   const errors=[];
   page.on('pageerror',e=>errors.push(e.message));
   await page.route('**/*',async route=>{
    const {origin,pathname}=new URL(route.request().url());
    if(origin!==site){errors.push(origin);return route.abort()}
    if(pathname.endsWith('kvl-supabase-browser-v1.mjs'))return route.fulfill({contentType:'text/javascript',body:`
     const user=${role==='guest'?'null':'{id:"test", email_confirmed_at:"ok"}'};
     export const supabase={auth:{onAuthStateChange(fn){window.logout=()=>fn('SIGNED_OUT',null)},
     getUser:async()=>({data:{user}}),getSession:async()=>({data:{session:{user,access_token:'test'}}})},
     functions:{invoke:async(name,opts)=>name==='member-access'?{data:{access:${['admin','member'].includes(role)}}}:
     {data:await (await fetch('/out',{method:'POST',body:JSON.stringify(opts.body)})).json()}}};`});
    if(pathname==='/out'){deliveries++;return route.fulfill({json:{code:'sent'}})}
    return fs.existsSync('.'+pathname)?route.fulfill({path:'.'+pathname}):route.abort();
   });
   for(role of ['guest','inactive','member','admin']){
    await page.goto(site+'/request.html');
    const blocked=['guest','inactive'].includes(role);
    await page.locator(blocked?'#login':'#request').waitFor({timeout:5000});
    assert.equal(await page.isVisible('#request'),!blocked);
    if(blocked)continue;
    await page.fill('#message','경기 일정 정정을 요청합니다.');
    if(role==='member'){
     await page.evaluate(()=>window.logout());
     assert.equal(await page.isVisible('#request'),false);
     assert.equal(await page.inputValue('#message'),'');
    }else{
     await page.click('#send');
     await page.getByText(/요청을 보냈습니다/).waitFor({timeout:5000});
    }
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
   }
   assert.equal(deliveries,1);
   assert.deepEqual(errors,[]);
   console.log(width,'guest, inactive, member logout, admin send OK');
   await page.close();
  }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
