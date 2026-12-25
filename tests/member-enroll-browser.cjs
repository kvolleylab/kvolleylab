// Use the repository's real SDK with all HTTP requests intercepted locally.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const site='https://kvolleylab.com';
const user={id:'fixture',email:'test@example.test',email_confirmed_at:'2026-01-01T00:00:00Z',
  app_metadata:{provider:'email'},user_metadata:{},aud:'authenticated',role:'authenticated'};
(async()=>{
  const browser=await chromium.launch({executablePath:process.env.CHROMIUM});
  try {
    for(const width of [360,1280]){
      const page=await browser.newPage({viewport:{width,height:800}});
      page.setDefaultTimeout(12000);
      let open=false, mode='not_enrolled', requests=0, enrollments=0;
      const errors=[];
      page.on('pageerror',e=>errors.push(e.message));
      await page.route('**/*',async route=>{
        const req=route.request(),url=new URL(req.url()),p=url.pathname;
        const respond=(json,status=200)=>route.fulfill({json,status,headers:{'access-control-allow-origin':site}});
        if(url.origin===site){
          if(p==='/data/member-access-v1.json')return respond({signupEnabled:open});
          if(p.startsWith('/assets/') || /^\/member-(login|signup)\.html$/.test(p))
            return route.fulfill({path:'.'+p});
          return route.abort();
        }
        if(p==='/auth/v1/signup'){
          requests++;
          assert.equal(url.searchParams.get('redirect_to'),site+'/member-signup.html?confirmed=1');
          return respond({...user,email_confirmed_at:null});
        }
        if(p==='/auth/v1/user')return respond(user);
        if(p==='/functions/v1/member-access')return mode==='admin'?
          respond({role:'admin',access:true}):respond({account_status:mode,access:false},403);
        if(p==='/functions/v1/member-enroll'){
          enrollments++;
          assert.equal(req.headers().authorization,'Bearer simulated');
          return respond({code:'active'});
        }
        return route.abort();
      });
      const signup=site+'/member-signup.html';
      await page.goto(signup);
      await page.getByText(/열려 있지/).waitFor();
      assert.equal(await page.isVisible('#signup'),false);
      open=true;
      await page.goto(site+'/member-login.html');
      await page.click('a[href="member-signup.html"]');
      await page.fill('#email',user.email);
      await page.fill('#password','example-test-password');
      await page.click('#signup button');
      await page.getByText(/스팸함/).waitFor();
      assert.equal(requests,1);
      assert.equal(enrollments,0);
      if(width===360) await page.goto('about:blank');
      await page.goto(signup+'?confirmed=1#access_token=simulated&refresh_token=fixture&expires_in=3600&token_type=bearer&type=signup');
      await page.click('#activate').catch(async e=>{console.log(await page.innerText('#status'),errors);throw e});
      await page.getByText(/가입을 완료했습니다/).waitFor();
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      for(mode of ['admin','pending','suspended']){
        await page.goto(signup);
        await page.getByText(mode==='admin'?/이미 이용/:/진행할 수 없/).waitFor();
        assert.equal(await page.isVisible('#activate'),false);
      }
      assert.equal(enrollments,1);
      assert.deepEqual(errors,[]);
      console.log(width,'closed, signup, callback, activation and account protections passed');
      await page.close();
    }
  } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
