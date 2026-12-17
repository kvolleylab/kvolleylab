import {supabase} from './kvl-supabase-browser-v1.mjs?v=20261124-auth-singleton-v1';
const FUNCTION_NAME='member-access';
const $=id=>document.getElementById(id),params=new URLSearchParams(location.search);

let uiEpoch=0;
let submitting=false;

function safeNext(){
  const raw=params.get('next')||'index.html';
  try{const u=new URL(raw,location.origin);if(u.origin!==location.origin)return'index.html';const route=u.pathname.split('/').pop();return /^[a-z0-9_-]+[.]html$/i.test(route)&&route!=='member-login.html'?route+u.search:'index.html'}catch{return'index.html'}
}
function message(text='',error=false){
  const el=$('memberLoginMessage');
  el.textContent=text;
  el.classList.toggle('error',error);
  el.hidden=!text;
  el.setAttribute('aria-live',error?'assertive':'polite');
}
function markCredentialsInvalid(invalid){
  $('memberEmail').setAttribute('aria-invalid',invalid?'true':'false');
  $('memberPassword').setAttribute('aria-invalid',invalid?'true':'false');
}
function loginErrorMessage(err){
  const code=String(err?.code||'').toLowerCase();
  const raw=String(err?.message||'');
  const lower=raw.toLowerCase();
  if(code==='invalid_credentials'||lower.includes('invalid login credentials'))return'이메일 또는 비밀번호가 올바르지 않습니다. 다시 확인해 주세요.';
  if(code==='over_request_rate_limit'||lower.includes('rate limit'))return'로그인 시도가 너무 많습니다. 잠시 후 다시 시도해 주세요.';
  return raw||'로그인에 실패했습니다. 다시 시도해 주세요.';
}
async function accessStatus(){const {data,error}=await supabase.functions.invoke(FUNCTION_NAME,{body:{action:'status'}});if(error)return null;return data}
async function syncOrigin(access){
  if(!config.privateOrigin)return;
  const headers={};
  if(access?.role==='admin'){
    const {data}=await supabase.auth.getSession();
    headers.Authorization='Bearer '+data.session.access_token;
  }
  const r=await fetch('/portal-session',{method:'POST',headers,redirect:'error'});
  if(!r.ok)throw Error('관리자 연결을 확인해 주세요.');
}
function showSignedOut(){$('social').hidden=!enabled;$('future').hidden=enabled;$('memberLoginForm').hidden=false;$('memberSignedIn').hidden=true;$('memberPassword').value=''}
function showSignedIn(user,access){
  $('social').hidden=true;$('future').hidden=true;
  $('memberLoginForm').hidden=true;$('memberSignedIn').hidden=false;
  $('memberAccountEmail').textContent=user.email||'로그인 계정';
  $('memberRoleBadge').textContent=access?.role==='admin'?'ADMIN':'MEMBER';
  $('memberWorkspaceButton').hidden=access?.role!=='admin';
  markCredentialsInvalid(false);
  message('');
}
async function refresh(){
  const epoch=uiEpoch;
  try{
    const {data,error}=await supabase.auth.getUser();
    if(epoch!==uiEpoch||submitting)return;
    if(error||!data.user){showSignedOut();return}
    const joining=params.get('join')==='1'&&enabled;
    if(joining){
      const {error:joinError}=await supabase.functions.invoke('member-portal',{body:{action:'join'}});
      if(joinError){showSignedOut();message('가입할 수 없습니다. 인증된 계정과 가입 가능 여부를 확인해 주세요.',true);return}
    }
    const access=await accessStatus();
    if(epoch!==uiEpoch||submitting)return;
    if(access?.access!==true){await supabase.auth.signOut({scope:'local'});if(epoch!==uiEpoch||submitting)return;showSignedOut();message('회원 이용 권한을 확인해 주세요.',true);return}
    await syncOrigin(access);
    showSignedIn(data.user,access);
    if(joining)location.replace(safeNext());
  }catch{
    if(epoch!==uiEpoch||submitting)return;
    showSignedOut();message('로그인 상태를 확인하지 못했습니다. 다시 시도해 주세요.',true);
  }
}
$('memberLoginForm').addEventListener('submit',async ev=>{
  ev.preventDefault();
  submitting=true;
  const epoch=++uiEpoch;
  const button=$('memberLoginButton');
  button.disabled=true;
  $('memberLoginForm').setAttribute('aria-busy','true');
  markCredentialsInvalid(false);
  message('로그인 정보를 확인하고 있습니다.');
  try{
    const email=$('memberEmail').value.trim(),password=$('memberPassword').value;
    const {data:signIn,error}=await supabase.auth.signInWithPassword({email,password});
    if(error){
      if(String(error.code||'').toLowerCase()==='invalid_credentials'||String(error.message||'').toLowerCase().includes('invalid login credentials')){
        await supabase.auth.signOut({scope:'local'}).catch(()=>{});
      }
      throw error;
    }
    if(!signIn?.user||!signIn?.session)throw new Error('로그인 세션을 확인할 수 없습니다.');
    const {data,error:userError}=await supabase.auth.getUser();
    if(userError||!data.user)throw userError||new Error('계정을 확인할 수 없습니다.');
    const access=await accessStatus();
    if(access?.access!==true){await supabase.auth.signOut({scope:'local'});throw new Error('회원 이용 권한을 확인해 주세요.')}
    if(epoch!==uiEpoch)return;
    await syncOrigin(access);
    showSignedIn(data.user,access);
    location.href=safeNext();
  }catch(err){
    if(epoch!==uiEpoch)return;
    showSignedOut();
    const invalid=String(err?.code||'').toLowerCase()==='invalid_credentials'||String(err?.message||'').toLowerCase().includes('invalid login credentials');
    markCredentialsInvalid(invalid);
    message(loginErrorMessage(err),true);
    if(invalid)$('memberPassword').focus();
  }finally{
    if(epoch===uiEpoch){
      submitting=false;
      button.disabled=false;
      $('memberLoginForm').removeAttribute('aria-busy');
    }
  }
});
$('memberEmail').addEventListener('input',()=>markCredentialsInvalid(false));
$('memberPassword').addEventListener('input',()=>markCredentialsInvalid(false));
$('memberContinueButton').addEventListener('click',()=>location.href='index.html');
$('memberWorkspaceButton').addEventListener('click',()=>location.href='admin-player-workspace.html');
$('memberLogoutButton').addEventListener('click',async()=>{++uiEpoch;submitting=false;await syncOrigin(null);await supabase.auth.signOut({scope:'local'});showSignedOut();markCredentialsInvalid(false);message('로그아웃했습니다.')});
const config=await fetch('data/member-access-v1.json',{cache:'no-store'}).then(r=>r.json()).catch(()=>({}));
const enabled=config.signupEnabled===true;
for(const btn of document.querySelectorAll('[data-provider]')){
  const provider=btn.dataset.provider;
  btn.hidden=!enabled||config[provider+'Enabled']!==true;
  btn.onclick=async()=>{
    const redirect=new URL('/member-login.html',location.origin);
    redirect.searchParams.set('join','1');
    redirect.searchParams.set('next',params.has('next')?safeNext():'member-portal.html');
    const {error}=await supabase.auth.signInWithOAuth({provider,options:{redirectTo:redirect.href}});
    if(error)message('간편 로그인 연결을 확인해 주세요.',true);
  };
}
void refresh();
