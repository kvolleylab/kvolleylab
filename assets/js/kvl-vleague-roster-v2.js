/* Native Competition V2 roster pane, 2026-27 V-League only. */
(function(g,f){const a=f();if(typeof module==='object'&&module.exports)module.exports=a;else g.KVLVLeagueRosterV2=a;})(typeof window==='object'?window:globalThis,function(){
'use strict';
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;','\'':'&#39;'}[c]));
const norm=x=>String(x||'').replace(/\s+/g,'').toLowerCase();
const isTarget=d=>/^KVL-COMP-VLEAGUE-[MW]-2026-27$/.test(String(d?.competitionId||''));
const official=x=>/^https:\/\/kovo\.co\.kr\/news\/official-notices\/[0-9]+$/.test(String(x||''));
function url(p,d,t){
 if(!/^KVL-P-\d{6}$/.test(String(p.playerId||'')))return'';
 const gender=d.competitionId.includes('-M-')?'men':'women';
 const ret='competition-engine.html?competition=v-league-'+gender+'-2026-27&view=rosters&team='+encodeURIComponent(t.code);
 const q=new URLSearchParams({id:p.playerId,return:ret});
 if(typeof window==='object'&&window.KVLPlayerIdCollisionV1?.isConflict(p.playerId))q.set('scope','pro');
 return 'player.html?'+q;
}
const schools=p=>[p.kvlHighSchool?{label:'고등학교',text:p.kvlHighSchool}:null,p.kvlUniversity?{label:'대학교',text:p.kvlUniversity}:null].filter(Boolean);
// Season-specific display evidence is separate from IDs and match eligibility.
let reviewsRequest;
const clubDomains={KAL:'jumbos',WRC:'wooriwon',KBI:'stars',SFB:'bluefangs'};
async function validatedView(view,rosters){
 if(view?.season!=='2026-27'||view.asOf!=='2026-12-13')return null;
 const fields=['number','name','position','playerId','registrationSource','lastChangeSource',
  'registrationDate','recordStatus','currentProjectionStatus'];
 const teams={};
 for(const code of Object.keys(clubDomains)){
  const entry=view.teams?.[code],players=rosters?.[code]?.players;
  if(!Array.isArray(players)||!Array.isArray(entry?.numbers))continue;
  const numbers=entry.numbers,all=new Set(players.map(p=>p.number));
  if(!numbers.length||numbers.length>=players.length||all.size!==players.length||
    new Set(numbers).size!==numbers.length||!numbers.every(n=>Number.isInteger(n)&&all.has(n)))continue;
  const rows=[...players].sort((a,b)=>a.number-b.number).map(p=>fields.map(field=>p[field]??null));
  const bytes=new TextEncoder().encode(JSON.stringify([numbers,rows]));
  const digest=await crypto.subtle.digest('SHA-256',bytes);
  const sha=Array.from(new Uint8Array(digest),x=>x.toString(16).padStart(2,'0')).join('');
  if(sha===entry.rosterSha256)teams[code]=numbers;
 }
 return {teams,asOf:view.asOf,discharge:view.return?.noticeId===158242&&view.return.date==='2026-10-27'};
}
async function loadClubView(rosters){
 try{
  const response=await fetch('data/team-rosters/v-league/club-view-2026-27.json',{
   cache:'no-store',signal:AbortSignal.timeout(3500)
  });
  if(response.ok)return await validatedView(await response.json(),rosters);
 }catch{/* Keep the full season roster if the dated subset is unavailable. */}
 return null;
}
async function loadReviews(raw){
 const clubs=raw?.competitionId==='KVL-COMP-VLEAGUE-M-2026-27'?loadClubView(raw.rosters):null;
 if(!reviewsRequest)reviewsRequest=fetch('data/team-rosters/v-league/kovo-profile-reviews-2026-27.json',{
  cache:'no-cache',signal:typeof AbortSignal.timeout==='function'?AbortSignal.timeout(6000):undefined
 }).then(async response=>{
  if(!response.ok)throw Error('KOVO review HTTP '+response.status);
  const data=await response.json();
  if(data.season!=='2026-27'||!/^\d{4}-\d{2}-\d{2}$/.test(data.asOf)||!Array.isArray(data.players))throw Error('Invalid KOVO review');
  const seen=new Set();
  for(const row of data.players){
   const key=[row.gender,row.team,row.name,row.number].join('|');
   if(seen.has(key)||!/^\d{7}$/.test(row.profileCode)||!Number.isInteger(row.registrationNotice)
    ||!/^\d{4}-\d{2}-\d{2}$/.test(row.dob)||(row.status&&!Number.isInteger(row.statusNotice)))throw Error('Invalid KOVO review row');
   seen.add(key);
  }
  return data;
 }).catch(error=>{reviewsRequest=null;throw error});
 const reviews=await reviewsRequest;
 return clubs?{...reviews,clubView:await clubs}:reviews;
}
const kovoProfile=r=>'https://user-api.kovo.co.kr/players/'+encodeURIComponent(r.profileCode);
const kovoNotice=id=>'https://kovo.co.kr/news/official-notices/'+encodeURIComponent(id);
function render(host,d,team,players){
 if(!isTarget(d)||!host||!team||!Array.isArray(players))return false;
 const leagueWide=team.leagueWide===true,club=p=>p.rosterTeam||team;
 const roster=players.map(p=>({...p}));
 const gender=d.competitionId.includes('-M-')?'M':'W';
 const view=!leagueWide&&gender==='M'?d.kovoReviews?.clubView:null;
 const subset=view?.teams?.[team.code];
 const numbers=Array.isArray(subset)&&subset.every(n=>roster.filter(p=>p.number===n).length===1)?new Set(subset):null;
 const inClub=p=>!numbers||numbers.has(p.number);
 const observed=numbers?roster.filter(inClub):roster;
 let current=!!numbers;
 const returned=p=>view?.discharge&&team.code==='KAL'&&p.playerId==='KVL-P-001542'&&p.name==='이준'&&
  p.registrationSource===kovoNotice(158242)&&p.registrationDate==='2026-10-27';
 const reviews=(d.kovoReviews?.players||[]).filter(r=>r.gender===gender&&r.team===team.code);
 const reviewFor=p=>reviews.find(r=>r.name===p.name&&r.position===p.position&&r.number===p.number&&kovoNotice(r.registrationNotice)===p.registrationSource);
 // Bind a dated status only to the reviewed season row. A later registration
 // or source change must not inherit the old team's status.
 const freeAgency=new Map();
 const notices=d.kovoReviews?.freeAgencyNotices;
 for(const notice of Array.isArray(notices)?notices:[]){
  if(notice?.gender!==gender||notice.team!==team.code||!Number.isSafeInteger(notice.noticeId)
   ||!Array.isArray(notice.players)||!/^\d{4}-\d{2}-\d{2}$/.test(notice.published)
   ||!/^\d{4}-\d{2}-\d{2}$/.test(notice.checked)||notice.checked<notice.published)continue;
  for(const person of notice.players){
   if(!person||!Number.isInteger(person.registrationNotice)||!Number.isInteger(person.lastChangeNotice))continue;
   const matches=roster.filter(p=>p.name===person.name&&p.number===person.number&&p.position===person.position
    &&p.registrationSource===kovoNotice(person.registrationNotice)&&p.lastChangeSource===kovoNotice(person.lastChangeNotice));
   if(matches.length===1)freeAgency.set(matches[0],notice);
  }
 }
 const changes=reviews.filter(r=>r.statusNotice);
 const standard=typeof window==='object'&&!!host.closest?.('.ktd-page');
 const codes={KOR:'kr',JPN:'jp',CAN:'ca',CHN:'cn',CUB:'cu',BRA:'br',IRI:'ir',GER:'de',PAK:'pk',USA:'us',THA:'th',CMR:'cm',IDN:'id',UKR:'ua',SRB:'rs'};
 const country=p=>codes[p.nationalityCode]||'';
 const flag=p=>country(p)?'<img class="kvl-rs-flag" src="assets/images/flags/'+(country(p)==='cm'?'club':'4x3')+'/'+country(p)+'.svg" alt="" decoding="async">':'';
 const vb=p=>/^https:\/\/(?:www\.)?volleybox\.net\/(?:ko\/)?[a-z0-9-]+-p\d+\/?$/i.test(p.volleybox||'')?'<a class="kvl-rs-vb" href="'+esc(p.volleybox)+'" target="_blank" rel="noopener noreferrer">VB-&gt;</a>':'—';
 const positions=['OH','OP','MB','S','L'];
 const matchesPos=(p,v)=>v==='all'||String(p.position||'').match(/OH|OP|MB|\bS\b|\bL\b/g)?.includes(v);
 const picks=roster.filter(p=>p.kvlDraft).length;
 const logo=/^(?:\/?assets\/|https:\/\/kvolleylab\.com\/assets\/)/.test(team.logo||'')?`<img src="${esc(team.logo)}" alt="" loading="lazy">`:'';
 host.innerHTML=`<div class="kvlrv2" data-vleague-roster-v2>
 ${leagueWide?'':`<header class="kvlrv2-header"><div class="kvlrv2-team-logo">${logo||'🏐'}</div><div>
 <p class="kvlrv2-eyebrow">2026–27 V-LEAGUE</p><h3>${esc(team.name)} 선수명단</h3>
 <p>${numbers||freeAgency.size?'시즌 등록 이력':'공식 등록 공시 기준'} ${roster.length}명${freeAgency.size?' (자유신분 공시 선수 '+freeAgency.size+'명 포함)':''} · 경기별 엔트리와 구분</p></div></header>`}
 ${numbers?`<section class="kvlrv2-snapshot">
 <div class="kvlrv2-filters" role="group" aria-label="명단 선택">
 <button type="button" data-period="current" aria-pressed="true">구단 명단 ${observed.length}명</button>
 <button type="button" data-period="season" aria-pressed="false">시즌 등록 이력 ${roster.length}명</button></div>
 <p><a href="https://${clubDomains[team.code]}.kovo.co.kr/teams/players?gender=1" target="_blank" rel="noopener noreferrer">${esc(view.asOf)} 구단 홈페이지</a> · <span data-period-note></span></p></section>`:''}
 ${changes.length?`<section class="kvlrv2-status"><h4>선수 등록 변동 · ${esc(d.kovoReviews.asOf)} 기준</h4>
 ${changes.map(r=>`<p><strong>${esc(r.name)} · ${esc(r.status)}</strong><br>${esc(r.period)} · <a href="${kovoNotice(r.statusNotice)}">KOVO 공시</a><br>생년월일 ${esc(r.dob)} · <a href="${kovoProfile(r)}">KOVO 프로필</a></p>`).join('')}</section>`:''}
 <div class="kvlrv2-columns"><section class="kvlrv2-list" aria-label="선수명단">
 <div class="kvlrv2-toolbar">${leagueWide?'':`<div class="kvlrv2-filters">
 <button type="button" data-filter="all" aria-pressed="true">${standard?'전체':'전체 선수'}</button>
 ${standard?'<button type="button" data-filter="foreign" aria-pressed="false">외국인만</button><button type="button" data-filter="kr" aria-pressed="false">한국인</button>':''}
 ${picks?`<button type="button" data-filter="rookie" aria-pressed="false">신인 등록 ${picks}</button>`:''}
 </div>`}${standard?'<div class="kvlrv2-filters kvl-rs-pos" role="group" aria-label="포지션 필터">'+['all',...positions].map(x=>'<button type="button" data-rs-pos="'+x+'" aria-pressed="'+(x==='all')+'">'+(x==='all'?'ALL POS':x)+'</button>').join('')+'</div>':''}${leagueWide?'':`<label><span class="sr-only">선수명 검색</span><input type="search" data-roster-search placeholder="선수명 검색" autocomplete="off"></label>`}</div>
 ${leagueWide?'<p class="kvl-lr-count" data-import-count></p>':''}
 <div class="kvlrv2-head" aria-hidden="true"><span>NO.</span><span>선수명</span><span>POS</span><span>키</span></div>
 <div class="kvlrv2-players" data-rows role="listbox" aria-label="선수 선택"></div></section>
 <aside class="kvlrv2-detail" data-detail aria-live="polite" aria-label="선수 상세정보"></aside></div></div>`;
 const list=host.querySelector('[data-rows]'),detail=host.querySelector('[data-detail]');
 const popup=standard?window.KVLTeamRosterStandardV1?.createProfilePopup(host,detail,{dismiss}):null;
 const desktop=()=>!!popup?.isDesktop();
 const key=p=>(leagueWide?club(p)?.code+'/':'')+String(p.number)+'/'+p.name;
 let filter='all',pos='all',search='',selected=desktop()?'':key(roster.find(p=>p.kvlDraft)||roster[0]||{});
 function dismiss(){
  const previous=selected;popup?.close();selected='';show();
  const row=[...list.querySelectorAll('[data-choice]')].find(el=>el.dataset.choice===previous);
  row?.focus({preventScroll:true});
 }
 function show(){
  const periodRows=current?observed:roster;
  if(numbers){
   const root=host.querySelector('[data-vleague-roster-v2]');
   if(root._kvlPeriodPlayers!==periodRows){
    root._kvlPeriodPlayers=periodRows;
    root.querySelector('[data-period-note]').textContent=current?'해당 날짜에 확인한 명단':'구단 명단에 없는 선수도 포함';
    if(picks)root.querySelector('[data-filter="rookie"]').textContent='신인 등록 '+periodRows.filter(p=>p.kvlDraft).length;
    if(standard)window.KVLTeamRosterStandardV1?.refreshProSummary?.(root,periodRows);
   }
  }
  const data=periodRows.filter(p=>filter==='all'||filter==='rookie'&&p.kvlDraft||filter==='foreign'&&country(p)&&country(p)!=='kr'||filter==='kr'&&country(p)==='kr').filter(p=>matchesPos(p,pos))
   .filter(p=>!search||norm(p.name).includes(norm(search))||norm(p.en).includes(norm(search))||String(p.number)===search||leagueWide&&[club(p).name,club(p).en,p.nationality,p.position].some(x=>norm(x).includes(norm(search))));
  if(leagueWide)host.querySelector('[data-import-count]').textContent=data.length+'명 표시 · 리그 전체 용병 '+roster.length+'명';
  if(!data.some(p=>key(p)===selected))selected=!desktop()&&data.length?key(data[0]):'';
  const scrollTop=list.scrollTop;
  list.innerHTML=data.length?data.map(p=>`<div role="option" tabindex="0" class="kvlrv2-row${key(p)===selected?' is-selected':''}" data-choice="${esc(key(p))}" aria-selected="${key(p)===selected}">
  <span class="kvlrv2-number">${standard&&p.number!=null?'#':''}${esc(p.number??'—')}</span><span class="kvlrv2-name">${url(p,d,club(p))?`<a class="kvlrv2-name-link" href="${esc(url(p,d,club(p)))}" aria-label="${esc(p.name)} 선수 프로필 보기"><strong>${esc(p.name)}</strong></a>`:`<strong>${esc(p.name)}</strong>`}${freeAgency.has(p)?'<small>자유신분 공시 · '+esc(freeAgency.get(p).published)+'</small>':''}${reviewFor(p)?.status?`<small>${esc(reviewFor(p).status)} · ${esc(d.kovoReviews.asOf)} 기준</small>`:''}${!inClub(p)&&!freeAgency.has(p)&&!reviewFor(p)?.status?'<small>구단 명단 미표시</small>':''}${leagueWide?`<button type="button" class="ktd-roster-club" data-import-team="${esc(club(p).code)}">${esc(club(p).name)}</button>`:''}${!standard&&p.en?`<small>${esc(p.en)}</small>`:''}</span>
  ${standard?`<span class="kvlrv2-dob">${esc(reviewFor(p)?.dob||p.dob||'—')}</span><span class="kvlrv2-pos">${esc(p.position||'—')}</span><span class="kvlrv2-height">${p.heightCm>0?esc(p.heightCm)+'cm':'—'}</span><span class="kvl-rs-nationality">${flag(p)}${esc(p.nationality||'미확인')}</span><span class="kvl-rs-vb-cell">${vb(p)}</span>`:`<span>${esc(p.position||'—')}</span><span>${p.heightCm>0?esc(p.heightCm)+'cm':'—'}</span>`}</div>`).join(''):'<p class="kvlrv2-empty">검색 결과가 없습니다.</p>';
  list.scrollTop=scrollTop;
  const p=roster.find(x=>key(x)===selected);
  if(!p){detail.hidden=desktop();detail.innerHTML='<p class="kvlrv2-empty">선수를 선택해 주세요.</p>';popup?.sync();return}
  detail.hidden=false;
  const review=reviewFor(p);
  const release=freeAgency.get(p);
  const dobText=review ? review.dob+(review.calendarUnspecified?' (음·양력 미표기)':'') : p.dob;
  const academic=schools(p),href=url(p,d,club(p)),draft=p.kvlDraft||null;
  const career=standard&&!draft?p.kvlCareerDraft:null;
  const evidence=standard?Object.values(p.kvlProfileEvidence||{}).flat():[];
  const sources=[...new Map(evidence.map(e=>[e.url||e.title,e])).values()];
  const careerRank=career?.kind==='trainee'?'수련선수 지명':career?career.round+'라운드 '+career.pick+'순위':'';
  const measurement=standard&&p.kvlProfileEvidence?.height_cm?.some(e=>e.kind==='reviewed_kovo_draft_registration')?' (드래프트 측정)':'';
  const round=Number.isInteger(draft?.round)?draft.round+'라운드 '+draft.pick+'순위':draft?.kind==='trainee'?'수련선수 지명':'공식 지명';
  detail.innerHTML=`<div class="kvlrv2-profile-head"><small>PLAYER</small>${popup?`<button type="button" class="kvl-rs-profile-close" data-kvl-rs-close>닫기 ×</button>`:''}<h3>${esc(p.name)}</h3>${standard&&p.en?`<span class="kvl-rs-english">${esc(p.en)}</span>`:''}<span>${esc(club(p).name)} · ${esc(p.position||'선수')}</span></div>
   <div class="kvlrv2-profile-content"><h4>선수 정보</h4>
   <dl class="kvlrv2-facts"><div><dt>등번호</dt><dd>#${esc(p.number??'—')}</dd></div>
   ${dobText?`<div><dt>생년월일</dt><dd>${esc(dobText)}</dd></div>`:''}
   ${p.heightCm>0?`<div><dt>신장</dt><dd>${esc(p.heightCm)}cm${esc(measurement)}</dd></div>`:''}${standard?`<div><dt>국적</dt><dd>${flag(p)}${esc(p.nationality||'미확인')}</dd></div><div><dt>Volleybox</dt><dd>${vb(p)}</dd></div>`:''}</dl>
   ${returned(p)?`<p><a href="${kovoNotice(158242)}">2026-10-27 전역 등록 · KOVO 공시</a></p>`:''}
   ${!inClub(p)&&!release&&!review?.status?'<p>구단 명단 미표시 · 등록 해지 여부는 확인되지 않았습니다.</p>':''}
   ${release?`<p class="kvlrv2-release"><strong>자유신분</strong> · 공시 당시 소속 ${esc(club(p).name)}<br>${esc(release.checked)} 기준 KOVO 남자부 구단 명단 미등록 · <a href="${kovoNotice(release.noticeId)}">${esc(release.published)} KOVO 공시</a></p>`:''}
   ${review?`<p class="kvlrv2-kovo-source">생년월일 · <a href="${kovoProfile(review)}">KOVO 공식 프로필</a>${review.statusNotice?` · <a href="${kovoNotice(review.statusNotice)}">${esc(review.status)} (${esc(d.kovoReviews.asOf)} 기준)</a>`:''}</p>`:''}
   ${academic.length?`<section class="kvlrv2-schools"><h4>출신학교</h4><div class="kvlrv2-school-grid">${academic.map(x=>`<div><small>${esc(x.label)}</small><strong>${esc(x.text)}</strong></div>`).join('')}</div></section>`:''}
   ${draft?`<section class="kvlrv2-pick"><small>2026–27 KOVO 신인드래프트</small><strong>${esc(club(p).name)} · ${esc(round)}</strong></section>`:''}
   ${career?`<section class="kvlrv2-pick kvlrv2-career-draft"><small>${esc(career.season)} KOVO 신인드래프트</small><strong>${esc(careerRank)}</strong></section>`:''}
   ${href?`<a class="kvlrv2-profile-link" href="${esc(href)}">선수 프로필 보기</a>`:''}
   ${official(p.registrationSource)||draft||sources.length?`<details class="kvlrv2-sources"><summary>공식 출처 보기</summary>
   ${official(p.registrationSource)?`<a href="${esc(p.registrationSource)}" target="_blank" rel="noopener noreferrer">KOVO 등록 공시</a>`:''}
   ${/^https:\/\/cdn\.kovo\.co\.kr\//.test(draft?.source||'')?`<a href="${esc(draft.source)}" target="_blank" rel="noopener noreferrer">신인드래프트 결과</a>`:''}
   ${sources.map(e=>e.url&&window.KVLVLeagueProfileEnrichmentV1?.safeSource(e.url)?`<a href="${esc(e.url)}" target="_blank" rel="noopener noreferrer">${e.kind==='official_club_profile'?'구단 공식 선수 프로필':'검수된 드래프트 자료'}</a>`:e.kind==='archived_mediaguide_extract'?`<span>${esc(e.season)} KOVO 미디어가이드 (검수자료)</span>`:'').join('')}
   </details>`:''}</div>`;
  if(standard&&globalThis.KVLCommonPlayerProfileV1){
   const api=globalThis.KVLCommonPlayerProfileV1;
   const ref={id:p.playerId,verified:p.profileLinkStatus==='verified-official-draft-registration'&&p.kvlDraft?.playerId===p.playerId,name:p.name,en:p.en,gender:d.competitionId.includes('-M-')?'M':'W',dob:p.dob,displayDob:review?dobText:undefined,position:p.position,height:p.heightCm,heightNote:measurement,affiliation:club(p).name,affiliationLabel:'시즌 소속',nationality:p.nationality,number:p.number,vb:p.volleybox,omitDetails:[...(academic.length?['education']:[]),...(draft||career?['draft']:[]),'sources']};
   if(api.mountSummary(detail,ref,'.kvlrv2-profile-head')){
    detail.querySelector('.kvlrv2-facts')?.remove();
    detail.querySelector('.kvlrv2-profile-content > h4')?.remove();
    api.attach(detail,ref);
   }
  }
  popup?.sync();
 }
 host.onclick=ev=>{
  if(ev.target.closest('[data-kvl-rs-close]')){dismiss();return}
  // The name link navigates; the surrounding row only selects this athlete.
  if(ev.target.closest('[data-import-team],.kvl-rs-vb')||(!standard&&ev.target.closest('.kvlrv2-name-link')))return;
  if(standard&&ev.target.closest('.kvlrv2-name-link'))ev.preventDefault();
  const period=ev.target.closest('[data-period]');
  if(numbers&&period){
   current=period.dataset.period==='current';
   host.querySelectorAll('[data-period]').forEach(b=>b.setAttribute('aria-pressed',String(b===period)));
   if(desktop()){popup.close();selected=''}
   list.scrollTop=0;show();return
  }
  const pb=ev.target.closest('[data-rs-pos]');if(pb){pos=pb.dataset.rsPos;host.querySelectorAll('[data-rs-pos]').forEach(x=>x.setAttribute('aria-pressed',String(x===pb)));show();return}
  const row=ev.target.closest('[data-choice]');
  if(row&&host.contains(row)){selected=row.dataset.choice;show();if(!desktop()&&typeof matchMedia==='function'&&matchMedia('(max-width:680px)').matches)detail.scrollIntoView({block:'start',behavior:'smooth'});return}
  const btn=ev.target.closest('[data-filter]');
  if(btn&&host.contains(btn)){filter=btn.dataset.filter;host.querySelectorAll('[data-filter]').forEach(x=>x.setAttribute('aria-pressed',String(x===btn)));show()}
 };
 host.onkeydown=ev=>{
  const row=ev.target.closest('[data-choice]');
  if(row&&ev.target===row&&host.contains(row)&&(ev.key==='Enter'||ev.key===' ')){
   ev.preventDefault();selected=row.dataset.choice;show();
  }
 };
 host.oninput=ev=>{if(ev.target.matches('[data-roster-search]')){search=ev.target.value.trim();show()}};
 show();return leagueWide?{setSearch(value){search=value;show()}}:true;
}
return {isTarget,schools,render,loadReviews,validatedView};
});