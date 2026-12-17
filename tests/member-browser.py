from playwright.sync_api import sync_playwright
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
import threading,json
class Handler(SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
threading.Thread(target=server.serve_forever,daemon=True).start()
base='http://127.0.0.1:'+str(server.server_port)
with sync_playwright() as pw:
 b=pw.chromium.launch(headless=True)
 for width in (390,1440):
  for role in ('guest','member','admin'):
   page=b.new_page(viewport={'width':width,'height':900})
   page.set_default_timeout(4000)
   errors=[]
   page.on('pageerror',lambda e:errors.append(str(e)))
   page.route('**/data/member-access-v1.json',lambda r:r.fulfill(json=dict(signupEnabled=True,googleEnabled=True,kakaoEnabled=True,turnstileSiteKey='test')))
   page.route('**/kvl-supabase-browser-v1.mjs*',lambda r:r.fulfill(content_type='text/javascript',body="""
   const role='%s';
   export const supabase={auth:{onAuthStateChange(){},getUser:async()=>({data:{user:role==='guest'?null:{}}}),signInWithOAuth:async x=>{window.login=x;return {}}},functions:{invoke:async(name,{body:p})=>{
   window.last=p;
   return {data:p.action==='players'?{items:[{name:'테스트',id:'01',position:'OH',team:'팀'}]}:p.action==='submit'?{id:3}:p.action==='status'?{admin:role==='admin'}:{items:[{id:3,category:'score',state:'new',subject:'<img src=x>',body:'내용',created:'2026-12-18',reply:'답변',memo:'비공개'}]}}}}};
   """%role))
   page.route('https://challenges.cloudflare.com/**',lambda r:r.fulfill(content_type='text/javascript',body="window.turnstile={render:(x,v)=>{v.callback();return 1},remove(){},getResponse:()=>'ok'}"))
   page.goto(base+'/member-portal.html')
   if role=='guest':
    page.get_by_text('로그인',exact=True).click()
    page.get_by_text('Google로 계속하기').click()
    assert page.evaluate('login.provider')=='google'
    page.get_by_text('카카오로 계속하기').click()
    assert page.evaluate('login.provider')=='kakao'
   else:
    page.get_by_text('수정 요청').click()
    assert page.locator('[name=subject]').input_value().endswith('테스트')
    page.locator('textarea').fill('테스트 문의입니다')
    page.get_by_text('접수하기').click()
    page.get_by_text('문의 #3 접수 완료').wait_for()
    page.locator('summary').click()
    assert not page.locator('img').count() and '비공개' not in page.locator('body').inner_text()
    assert page.get_by_text('문의 관리').count()==int(role=='admin')
    if role=='admin':
     page.get_by_text('문의 관리').click()
     page.locator('summary').click()
     page.locator('[name=memo]').fill('QA')
     page.get_by_text('저장',exact=True).click()
     page.get_by_text('저장했습니다.').wait_for()
   assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
   assert not errors,errors
   print(width,role,'passed')
   page.close()
 b.close()
server.shutdown()
