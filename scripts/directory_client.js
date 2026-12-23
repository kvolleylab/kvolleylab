// Installed before the legacy readers, only in the generated web build.
(()=>{
  const paths=/*ROUTES*/null;
  const original=window.fetch.bind(window);
  const pending=new Map();
  let closed=false, session;
  function notice(message,login=false){
    const show=()=>{
      if(document.getElementById('directory-notice'))return;
      const box=document.createElement('aside');
      box.id='directory-notice';
      box.setAttribute('role','status');
      box.style.cssText='padding:14px 18px;background:#edf4fb;color:#122744;font:15px Arial,sans-serif';
      box.textContent=message;
      if(login){
        const link=document.createElement('a');
        const next=location.pathname.lastIndexOf('/')===0?
          location.pathname+location.search+location.hash:'/players.html';
        link.href='/member-login.html?'+new URLSearchParams({next});
        link.textContent=' 로그인';
        box.append(link);
      }
      const main=document.querySelector('main');
      if(main)main.before(box);
      else document.body.prepend(box);
    };
    if(document.body)show();
    else document.addEventListener('DOMContentLoaded',show,{once:true});
  }
  function close(){
    closed=true;
    pending.clear();
    document.documentElement.style.visibility='hidden';
  }
  addEventListener('pagehide',close);
  addEventListener('pageshow',e=>{if(e.persisted)location.reload()});
  async function connect(){
    const {supabase}=await import('/assets/js/kvl-supabase-browser-v1.mjs?v=20261124-auth-singleton-v1');
    let current;
    supabase.auth.onAuthStateChange((event,s)=>{
      const id=s?.user?.id||null;
      if(event==='SIGNED_OUT'||(current!==undefined&&current!==id)){
        close();
        setTimeout(()=>location.reload(),0);
      }
      current=id;
    });
    const {data,error}=await supabase.auth.getSession();
    if(error||!data.session||closed){
      notice('선수 정보는 로그인 후 조회할 수 있습니다.',true);
      throw Error('Authentication required');
    }
    current=data.session.user.id;
    return supabase;
  }
  async function load(key){
    const client=await (session??=connect());
    const {data,error}=await client.functions.invoke('directory-read',{body:{key}});
    if(closed)throw Error('Session ended');
    if(error||!data||!Object.hasOwn(data,'value')){
      notice(error?.context?.status===403?'해당 선수 정보의 조회 권한이 없습니다.':'선수 정보를 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.');
      throw Error('Directory unavailable');
    }
    return data.value;
  }
  window.fetch=async function(input,init){
    const url=new URL(input?.url||input,document.baseURI);
    if(url.origin!==location.origin)return original(input,init);
    const key=url.pathname.startsWith('/_directory/')?url.pathname.slice(12):paths[url.pathname];
    if(!key)return original(input,init);
    if(closed)throw Error('Session ended');
    if(!pending.has(key))pending.set(key,load(key).finally(()=>pending.delete(key)));
    const value=await pending.get(key);
    if(closed)throw Error('Session ended');
    return new Response(typeof value==='string'?value:JSON.stringify(value),
      {headers:{'Cache-Control':'private, no-store','Content-Type':typeof value==='string'?'text/plain':'application/json'}});
  };
})();
