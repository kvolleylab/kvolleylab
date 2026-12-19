import {supabase} from './kvl-supabase-browser-v1.mjs?v=20261124-auth-singleton-v1';
const $=s=>document.querySelector(s),view=$('#view'),notice=$('#notice');
const categories={profile:'선수 정보 수정',add:'선수 추가',score:'경기 일정·결과 오류',league:'대회·리그 추가',source:'자료 제공',bug:'홈페이지 오류',idea:'기능 개선',other:'기타 문의'};
const states={new:'신규',review:'검토 중',done:'처리 완료',spam:'스팸'};
const messages={wait:'10분 간격으로 접수할 수 있습니다.',daily:'오늘 접수 한도에 도달했습니다.',duplicate:'최근 7일 이내에 접수한 내용입니다.',blocked:'문의 작성이 제한된 계정입니다.',challenge:'자동 등록 방지 인증을 다시 진행해 주세요.',invalid:'입력 내용을 확인해 주세요.',closed:'회원 서비스 준비 중입니다.',denied:'이용 권한을 확인해 주세요.',login:'다시 로그인해 주세요.'};
const config=await fetch('data/member-access-v1.json',{cache:'no-store'}).then(r=>r.json()).catch(()=>({}));
let epoch=0,admin=false,widget;
async function api(action,fields={}){
 const {data,error}=await supabase.functions.invoke('member-portal',{body:{...fields,action}});
 if(error){let code;try{code=(await error.context.json()).error}catch{}
 throw Error(messages[code]||'요청을 처리하지 못했습니다. 잠시 후 다시 시도해 주세요.')}
 return data;
}
function add(parent,tag,text,props={}){
 const el=document.createElement(tag);el.textContent=text;Object.assign(el,props);parent.append(el);return el;
}
function field(form,title,name,tag,props={},options){
 const input=add(add(form,'label',title),tag,'',{name,...props});
 if(options)for(const [k,v] of Object.entries(options))add(input,'option',v,{value:k});
 return input;
}
function bind(form,action){
 const current=epoch;
 form.onsubmit=async ev=>{
  ev.preventDefault();const btn=form.querySelector('button');if(btn.disabled)return;
  btn.disabled=true;notice.textContent='';
  try{await action(Object.fromEntries(new FormData(form)),current)}
  catch(e){if(current===epoch){notice.textContent=e.message;notice.scrollIntoView();if(widget!=null)window.turnstile?.reset(widget)}}
  finally{btn.disabled=false}
 };
}
function compose(player){
 const section=add(view,'section','');
 add(section,'h1','문의 및 제안');
 add(section,'p','하루 3건 · 10분 간격 · 한국시간 기준\n답변은 내 문의에서 확인하세요. 개인정보와 비공개 자료는 입력하지 마세요.',{className:'hint'});
 const form=add(section,'form','');
 field(form,'유형','category','select',{},categories);
 field(form,'제목','subject','input',{required:true,maxLength:100,value:player?('선수 정보 수정 · '+player.name).slice(0,100):''});
 field(form,'내용','body','textarea',{required:true,minLength:5,maxLength:2000,placeholder:'수정할 내용과 공개 출처 링크를 함께 적어 주세요.',value:player?'선수 ID '+player.id+'\n':''});
 const box=add(form,'div','');
 const btn=add(form,'button','접수하기',{disabled:true});
 if(!config.turnstileSiteKey){box.textContent='인증 설정 후 접수가 열립니다.';return}
 const start=()=>{
  if(!box.isConnected)return;
  widget=window.turnstile.render(box,{sitekey:config.turnstileSiteKey,action:'inquiry',size:'flexible',callback:()=>btn.disabled=false,'expired-callback':()=>btn.disabled=true});
 };
 if(window.turnstile)start();
 else add(document.head,'script','',{src:'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit',onload:start,onerror:()=>box.textContent='인증을 불러오지 못했습니다. 새로고침해 주세요.'});
 bind(form,async(values,n)=>{
  const {id}=await api('submit',{category:values.category,subject:values.subject,body:values.body,proof:window.turnstile.getResponse(widget)});
  if(epoch===n){openTab('list');notice.textContent='문의 #'+id+' 접수 완료'}
 });
}
function directory(){
 const section=add(view,'section','');
 add(section,'h1',admin?'전체 선수 검색':'국내·V-리그 선수 검색');
 const form=add(section,'form','',{className:'row'});
 add(form,'input','',{name:'q',maxLength:60,placeholder:'선수명 또는 팀명',ariaLabel:'선수명 또는 팀명'});
 add(form,'button','검색');
 add(section,'p','검색 결과는 최대 100명까지 표시됩니다.',{className:'hint'});
 const results=add(section,'div','');
 bind(form,async(values,n)=>{
  results.replaceChildren();const {items}=await api('players',values);if(n!==epoch)return;
  if(!items.length)add(results,'p','검색 결과가 없습니다.');
  for(const item of items){
   const row=add(results,'div','',{className:'player'});
   add(row,'strong',item.name);
   add(row,'span',[item.team,item.position,item.height&&item.height+'cm',item.nationality].filter(Boolean).join(' · '));
   add(row,'button','수정 요청',{className:'light',onclick:()=>openTab('submit',item)});
  }
 });
 form.requestSubmit();
}
async function tickets(op,n,before){
 const manage=op==='inbox';
 const {items}=await api(op,before?{before:String(before)}:{});if(n!==epoch)return;
 if(!items.length)add(view,'p',before?'마지막 문의입니다.':'접수된 문의가 없습니다.');
 for(const t of items){
  const box=add(view,'details','');
  add(box,'summary',states[t.state]+' · '+t.subject);
  add(box,'small','#'+t.id+' · '+categories[t.category]+' · '+new Date(t.created).toLocaleString('ko-KR',{timeZone:'Asia/Seoul'}));
  add(box,'p',t.body);
  if(!manage){if(t.reply)add(box,'p','답변\n'+t.reply);continue}
  add(box,'small','작성자 '+t.author+(t.blocked_until?' · 제한 종료 '+t.blocked_until:''),{style:'overflow-wrap:anywhere'});
  const form=add(box,'form','');
  field(form,'처리 상태','state','select',{},states).value=t.state;
  field(form,'회원에게 보이는 답변','reply','textarea',{value:t.reply,maxLength:2000});
  field(form,'관리자 전용 메모','memo','textarea',{value:t.memo,maxLength:2000});
  field(form,'문의 작성 제한','block','select',{}, {'':'변경 없음','7':'7일','30':'30일',forever:'영구',lift:'해제'}).value='';
  add(form,'button','저장');
  bind(form,async(values,k)=>{
   if(values.block&&!confirm('이 작성자의 문의 제한을 변경할까요?'))return;
   await api('manage',{...values,id:String(t.id)});if(k===epoch){openTab(op);notice.textContent='저장했습니다.'}
  });
 }
 if(items.length===30)add(view,'button','더 보기',{onclick:async ev=>{
  const b=ev.currentTarget;b.disabled=true;
  try{await tickets(op,n,items.at(-1).id);b.remove()}catch(e){b.disabled=false;notice.textContent=e.message}
 }});
}
function openTab(op,player){
 const n=++epoch;notice.textContent='';view.replaceChildren();
 if(widget!=null){window.turnstile.remove(widget);widget=null}
 for(const b of document.querySelectorAll('nav button'))b.classList.toggle('active',b.value===op);
 if(op==='submit')compose(player);
 else if(op==='players')directory();
 else tickets(op,n).catch(e=>{if(n===epoch)notice.textContent=e.message});
}
async function init(){
 const {data}=await supabase.auth.getUser();
 view.replaceChildren();
 if(!data.user){
  const s=add(view,'section','');add(s,'h1','로그인이 필요합니다');
  add(s,'p','국내·V-리그 선수 검색과 문의 및 제안은 회원만 이용할 수 있습니다.');
  add(s,'a','로그인',{className:'btn',href:'member-login.html?next='+encodeURIComponent('member-portal.html'+location.search)});return;
 }
 $('#logout').hidden=false;
 $('#logout').onclick=async()=>{await fetch('/portal-session',{method:'POST',redirect:'error'}).catch(()=>{});await supabase.auth.signOut({scope:'local'});location.replace('index.html')};
 admin=(await api('status')).admin===true;
 $('#role').textContent=admin?'관리자':'일반회원';
 const tabs={players:'선수 검색',submit:'문의 및 제안',list:'내 문의'};
 if(admin)tabs.inbox='문의 관리';
 for(const [key,value] of Object.entries(tabs))add($('nav'),'button',value,{value:key,onclick:()=>openTab(key)});
 if(admin)add($('nav'),'a','관리자 선수 공간',{href:'admin-player-workspace.html',className:'btn'});
 const tab=new URLSearchParams(location.search).get('tab');
 openTab(Object.hasOwn(tabs,tab)?tab:'players');
}
supabase.auth.onAuthStateChange(event=>{if(event==='SIGNED_OUT'){++epoch;view.replaceChildren();location.replace('index.html')}});
window.addEventListener('pageshow',ev=>{if(ev.persisted)location.reload()});
init().catch(e=>view.textContent=e.message);
