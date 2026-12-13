import {escapeHTML as esc} from './player-workspace-core.mjs?v=20261111-pro-1';

export function volleyboxKey(url){
 const m=String(url||'').trim().match(/^https:\/\/(?:(women|www)\.)?volleybox\.net\/(?:[a-z]{2}\/)?[\w-]+-p([1-9]\d*)\/?(?:[?#][^\s]*)?$/i);
 return m ? (m[1]?.toLowerCase()==='women'?'women:':'men:')+m[2] : '';
}
export function linkedPlayer(profile,catalog,blocked){
 const vb=volleyboxKey(profile.vb);
 const candidates=catalog.filter(p=>profile.linked_id ? p.id===profile.linked_id : vb && volleyboxKey(p.volleybox)===vb);
 if(candidates.length!==1)return null;
 const p=candidates[0];
 if(blocked(p.id)||(profile.gender&&p.gender&&profile.gender!==p.gender)||
    (profile.dob&&p.birthDate&&profile.dob!==p.birthDate)||
    (vb&&volleyboxKey(p.volleybox)&&volleyboxKey(p.volleybox)!==vb))return null;
 return p;
}
export function scoutingCard(row){
 const p=row.profile;
 return `<article class="player-card"><div class="card-head"><div class="card-name"><h3>${esc(p.name)}</h3><small>${esc(p.en)}</small></div></div>
 <div class="card-affiliation"><strong>${esc(p.club||'소속 미확인')}</strong><span>${esc([p.country,p.league].filter(Boolean).join(' · '))}</span></div>
 <div class="card-meta"><span>포지션<b>${esc(p.position||'—')}</b></span><span>국적<b>${esc(p.nationality||'—')}</b></span><span>신장<b>${esc(p.height?p.height+'cm':'—')}</b></span></div>
 <p class="small muted">최초 관찰 · ${esc([row.first_season,row.first_club].filter(Boolean).join(' · ')||'시즌·팀 미입력')}</p>
 <div class="card-bottom"><button class="button secondary" type="button" data-scout-edit="${esc(row.id)}">기록 열기</button>
 ${row.linked?'<button class="card-detail" type="button" data-profile="'+esc(row.linked.id)+'">공통 프로필</button>':''}
 ${volleyboxKey(p.vb)?'<a href="'+esc(p.vb)+'" target="_blank" rel="noopener noreferrer">VB →</a>':''}</div></article>`;
}
export function scoutSearchRow(row){
 const p=row.profile;
 return {id:row.id,scout:row,name:p.name,nameEn:p.en,team:p.club,school:p.club,code:[p.country,p.league].join(' '),
  rawPosition:p.position,gender:p.gender,nationality:p.nationality,birthDate:p.dob,level:'international'};
}

export function initScoutEditor({api,items,catalog,bookmarks,blocked,openPublic,reload,owner}){
 const dialog=document.getElementById('scoutDialog'),form=dialog.querySelector('form'),status=form.querySelector('[role=status]');
 const save=form.querySelector('[type=submit]'),remove=form.querySelector('[data-scout-remove]');
 let editing=null,id='',account='',busy=false;
 const values=()=>Object.fromEntries(new FormData(form));
 function open(row=null){
  if(!owner()||busy)return;
  editing=row;id=row?.id||crypto.randomUUID();account=owner();form.reset();status.textContent='';
  for(const [k,v] of Object.entries(row?.profile||{})){if(form.elements[k])form.elements[k].value=v}
  dialog.querySelector('h2').textContent=row?'내 선수 기록':'관심 선수 추가';
  const video=dialog.querySelector('[data-scout-video]');
  video.hidden=!/^https:\/\//.test(row?.profile.video||'');
  if(video.hidden)video.removeAttribute('href');else video.href=row.profile.video;
  remove.hidden=!row;
  if(!dialog.open)dialog.showModal();
 }
 function close(){dialog.close();form.reset();editing=null;id='';account='';status.textContent=''}
 async function submit(ev){
  ev.preventDefault();if(busy||!account||account!==owner())return;
  const profile=values(),vb=volleyboxKey(profile.vb);
  if(profile.vb&&!vb){status.textContent='Volleybox 선수 프로필 주소를 입력해 주세요.';return}
  if(!vb&&!(profile.name.trim()&&(profile.club.trim()||profile.dob||profile.nationality.trim()))){
   status.textContent='이름과 소속팀·생년월일·국적 중 하나를 입력하거나 Volleybox 링크를 붙여넣으세요.';return;
  }
  const existing=vb&&items().find(r=>r.vb_key===vb&&r.id!==editing?.id);
  if(existing){
   if(editing){status.textContent='이 Volleybox 선수는 이미 별도의 카드에 등록되어 있습니다.';return}
   open(existing);status.textContent='이미 등록한 선수의 카드를 열었습니다.';return;
  }
  const linked=linkedPlayer(profile,catalog(),blocked);
  if(profile.linked_id&&!linked){status.textContent='공통 선수 ID와 성별·생년월일·Volleybox를 확인해 주세요.';return}
  if(!editing&&linked&&bookmarks().has(linked.id)&&!profile.memo&&!profile.video){close();openPublic(linked.id);return}
  const requestId=id,requestOwner=account;
  busy=true;save.disabled=true;remove.disabled=true;
  try{
   const result=await api(editing?'scout_edit':'scout_add',{id,revision:editing?.revision,profile});
   if(requestOwner!==owner()||requestId!==id)return;
   close();await reload();busy=false;
   if(result.created===false&&owner()===requestOwner){const row=items().find(r=>r.id===result.id);if(row)open(row)}
  }catch{if(id===requestId)status.textContent='저장하지 못했습니다. 중복 등록이나 다른 창의 변경 여부를 확인해 주세요.'}
  finally{busy=false;save.disabled=false;remove.disabled=false}
 }
 form.addEventListener('submit',submit);
 remove.addEventListener('click',async()=>{
  if(busy||!editing||account!==owner()||!confirm('이 선수의 개인 카드와 카드에 적은 메모를 삭제할까요?'))return;
  const requestId=id,requestOwner=account;
  busy=true;save.disabled=true;remove.disabled=true;
  try{await api('scout_delete',{id,revision:editing.revision});if(requestOwner===owner()&&id===requestId){close();await reload()}}
  catch{if(id===requestId)status.textContent='삭제하지 못했습니다. 목록을 다시 불러와 주세요.'}
  finally{busy=false;save.disabled=false;remove.disabled=false}
 });
 dialog.querySelector('[data-scout-close]').addEventListener('click',close);
 dialog.addEventListener('cancel',ev=>{ev.preventDefault();close()});
 return {open,close};
}
