import {supabase} from './kvl-supabase-browser-v1.mjs?v=20261124-auth-singleton-v1';
const el=id=>document.getElementById(id);
let epoch=0, account=null;
function status(text,error=false){
  el('status').textContent=text;
  el('status').classList.toggle('error',error);
}
function lock(text){
  ++epoch;
  account=null;
  el('request').reset();
  el('request').hidden=true;
  el('login').hidden=false;
  el('count').textContent='0 / 2,000';
  status(text);
}
async function init(){
  const current=epoch;
  try{
    const {data,error}=await supabase.auth.getUser();
    if(current!==epoch)return;
    if(error||!data.user||data.user.is_anonymous)return lock('로그인한 회원만 요청을 보낼 수 있습니다.');
    const access=await supabase.functions.invoke('member-access',{body:{action:'status'}});
    if(current!==epoch)return;
    if(access.error||access.data?.access!==true)return lock('활성 회원 계정으로 로그인해 주세요.');
    account=data.user.id;
    el('contact').disabled=!data.user.email_confirmed_at;
    el('request').hidden=false;
    status('내용은 운영팀 메일로 전달됩니다. 1분에 1건, 24시간에 최대 5건까지 보낼 수 있습니다.');
  }catch{if(current===epoch)lock('로그인 상태를 확인하지 못했습니다. 다시 로그인해 주세요.')}
}
supabase.auth.onAuthStateChange((event,session)=>{
  if(event==='SIGNED_OUT'||(account && session?.user?.id!==account))lock('계정이 변경되었습니다. 다시 로그인해 주세요.');
});
el('message').oninput=()=>{el('count').textContent=el('message').value.length+' / 2,000'};
el('request').onsubmit=async e=>{
  e.preventDefault();
  if(!account||el('send').disabled)return;
  const message=el('message').value.trim();
  if(message.length<5){status('요청 내용을 5자 이상 입력해 주세요.',true);return}
  const current=epoch;
  const body={message,category:el('category').value,contact:el('contact').checked};
  for(const id of ['message','category','contact','send'])el(id).disabled=true;
  status('운영팀에 보내고 있습니다.');
  try{
    const {data,error}=await supabase.auth.getSession();
    if(current!==epoch)return;
    if(error||!data.session?.access_token||data.session.user.id!==account)return lock('다시 로그인해 주세요.');
    const result=await supabase.functions.invoke('member-request',{
      headers:{Authorization:'Bearer '+data.session.access_token},body
    });
    if(current!==epoch)return;
    const code=result.error?.context?.status;
    if(code===401||code===403)return lock('활성 회원 계정으로 다시 로그인해 주세요.');
    if(code===429){status('전송 한도에 도달했습니다. 시간을 두고 다시 시도해 주세요.',true);return}
    if(result.error||result.data?.code!=='sent')throw Error();
    el('request').reset();
    el('request').hidden=true;
    status('운영팀에 요청을 보냈습니다. 감사합니다.');
  }catch{
    if(current===epoch)status('발송을 확인하지 못했습니다. 작성한 내용은 이 화면에 남아 있습니다.',true);
  }finally{
    if(current===epoch)for(const id of ['message','category','contact','send'])el(id).disabled=false;
  }
};
window.addEventListener('pagehide',()=>lock('로그인 상태를 확인해 주세요.'));
window.addEventListener('pageshow',event=>{if(event.persisted)location.reload()});
void init();
