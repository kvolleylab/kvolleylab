// Protected search + detail. This entry point never loads the legacy public masters.
export function mountDirectory(root,client){
  const doc=root.ownerDocument;
  function element(tag,text=''){
    const node=doc.createElement(tag);
    node.textContent=text;
    return node;
  }
  const form=element('form'),input=element('input'),submit=element('button','검색');
  input.type='search';input.maxLength=60;input.placeholder='선수명 또는 소속 검색';
  input.setAttribute('aria-label',input.placeholder);
  form.append(input,submit);
  const status=element('p'),results=element('section');
  status.setAttribute('role','status');
  root.replaceChildren(form,status,results);
  let generation=0;
  function reset(message){
    generation++;
    results.replaceChildren();
    status.textContent=message;
  }
  function button(label,handler){
    const node=element('button',label);
    node.type='button';
    node.onclick=handler;
    return node;
  }
  async function load(body,previous=[]){
    reset('불러오는 중입니다.');
    const generationAtStart=generation;
    try{
      const {data,error}=await client.functions.invoke('player-directory',{body});
      if(generationAtStart!==generation)return;
      if(error||!Array.isArray(data?.players))throw Error();
      status.textContent=data.players.length?'':'검색 결과가 없습니다.';
      if(body.id){
        const p=data.players[0];
        if(p?.id!==body.id)throw Error();
        results.append(element('h2',p.name),element('p',p.english),
          element('p',[p.team,p.season,p.position,p.jersey&&'#'+p.jersey,p.nationality].filter(Boolean).join(' · ')));
      }else{
        for(const p of data.players){
          results.append(button([p.name,p.team,p.position].filter(Boolean).join(' · '),
            ()=>load({id:p.id},[...previous,body])));
        }
        if(data.next)results.append(button('다음',()=>load({...body,after:data.next},[...previous,body])));
      }
      if(previous.length)results.append(button('이전',()=>load(previous.at(-1),previous.slice(0,-1))));
    }catch{
      if(generationAtStart===generation)reset('조회할 수 없습니다. 로그인 상태와 접근 권한을 확인해 주세요.');
    }
  }
  form.onsubmit=e=>{e.preventDefault();load({q:input.value.trim()})};
  function clear(){input.value='';reset('다시 검색해 주세요.')}
  const {data:{subscription}}=client.auth.onAuthStateChange(event=>{
    if(event!=='INITIAL_SESSION'&&event!=='TOKEN_REFRESHED')clear();
  });
  doc.defaultView.addEventListener('pagehide',clear);
  status.textContent='선수명이나 소속을 입력해 주세요.';
  return ()=>{clear();subscription.unsubscribe();doc.defaultView.removeEventListener('pagehide',clear);root.replaceChildren()};
}
export async function startDirectory(root){
  const {supabase}=await import('./kvl-supabase-browser-v1.mjs?v=20261124-auth-singleton-v1');
  return mountDirectory(root,supabase);
}
