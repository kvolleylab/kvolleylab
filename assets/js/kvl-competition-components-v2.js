/* K-Volley Lab · Competition V2 shared component renderer
 * Visual source of truth: validated AVC men/women production.
 * Calendar / schedule / standings / knockout / participants all emit the frozen AVC class structure.
 * Competition adapters normalize data only and MUST NOT create component HTML.
 */
(()=>{
'use strict';
const WEEK=['일','월','화','수','목','금','토'];
const runtime={stage:'전체',pool:'전체'};
const q=(s,r=document)=>r.querySelector(s),qa=(s,r=document)=>[...r.querySelectorAll(s)];
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const data=()=>window.KVL_COMPETITION_V2_DATA||{};
const familyOf=d=>String(d?.competitionFamily||d?.family||'').toLowerCase();
const isDomesticLike=d=>familyOf(d)==='domestic'||familyOf(d)==='pro';
const hasDomesticRoster=d=>isDomesticLike(d)&&d.structure?.roster?.mode==='full'&&d.structure?.roster?.layout==='domestic-snapshot';
const hasClubRoster=d=>hasDomesticRoster(d)&&d.structure?.roster?.profile==='club';
const txt=(e,v)=>{if(e&&v!==undefined&&v!==null)e.textContent=String(v);};
const name=t=>t?.name||t?.nameKo||t?.countryKo||t?.country_ko||t?.name_ko||t?.en||t?.nameEn||t?.country||t?.name_en||'미정';
const profileName=t=>t?.schoolDisplayName||name(t);
const en=t=>t?.en||t?.nameEn||t?.country||t?.name_en||'';
const code=t=>t?.code||t?.teamCode||'';
const flag=t=>t?.flag||t?.flagUrl||'';
const logo=t=>t?.logo||t?.logoUrl||t?.emblem||flag(t);
const isRegional=d=>d?.structure?.audience==='comprehensive';
const regionMark=(t,cls='')=>`<span class="${cls} kvl-region-mark" aria-label="대표 지역 ${esc(t?.region||'미확인')}">${esc(t?.region||'지역 미확인')}</span>`;
const mid=m=>m?.id||m?.matchId||m?.match_id||'';
const date=m=>m?.date||m?.dateKst||m?.date_kst||'';
const time=m=>m?.time||m?.timeKst||m?.time_kst||'';
const stage=m=>m?.stageLabel||m?.stage||m?.round||'경기';
const pool=m=>m?.group||m?.pool||'';
const round=m=>String(m?.round||'').toUpperCase();
const venue=m=>m?.venueLabel||m?.venue?.arena||m?.venue?.cityKo||m?.venue?.city_ko||m?.venue?.countryKo||m?.venue?.country_ko||'';
const isNotRequired=m=>m?.notRequired===true||String(m?.status||'').toLowerCase()==='not_required';
const nonPlayReason=m=>m?.non_play_reason==='qualification_gap'?'준PO 미개최':'시리즈 종료';
function score(m){const s=m?.score;if(!s)return null;const hv=s.home??s.homeSets??s.home_sets,av=s.away??s.awaySets??s.away_sets;if(hv===null||hv===undefined||hv===''||av===null||av===undefined||av==='')return null;const h=Number(hv),a=Number(av);return Number.isFinite(h)&&Number.isFinite(a)?{home:h,away:a,sets:Array.isArray(m.reportedSets)?m.reportedSets:Array.isArray(s.sets)?s.sets:[]}:null;}
function fmtDate(v){if(!v)return '일정 미정';const d=new Date(`${v}T12:00:00Z`);return `${Number(v.slice(5,7))}월 ${Number(v.slice(8,10))}일 (${WEEK[d.getUTCDay()]})`;}
const viewUrl=(view,params)=>window.KVLCompetitionTemplateV2.viewUrl(view,params);
const participant=ref=>window.KVLCompetitionDataV2.participant(data(),ref);
function resolveTeam(ref,d=data()){
  const raw=ref&&typeof ref==='object'?ref:{code:String(ref||'')};
  const key=String(code(raw)||'').trim().toUpperCase();
  const p=(d.participants||[]).find(x=>String(code(x)||'').trim().toUpperCase()===key)||participant(raw);
  return p?{...p,...raw,code:p.code}:raw;
}
function teamLink(t,content=esc(name(t)),extraClass=''){const p=participant(t),cls=['kvl-team-link',extraClass].filter(Boolean).join(' ');return p?`<a class="${cls}" data-team-results="${esc(p.code)}" href="${esc(viewUrl('team',{team:p.code}))}" aria-label="${esc(name(p))} 경기결과">${content}</a>`:content;}
function rosterAction(d,t){const target=window.KVLCompetitionDataV2.rosterTarget(d,t),pending=!!t?.code&&d.structure?.roster?.allowPendingSelect===true&&target.mode==='full',available=target.available||pending;return {...target,available,href:available?(target.mode==='full'?viewUrl('rosters',{team:t.code})+'#team-roster':target.url):null};}
function rosterButton(d,t){const domestic=isDomesticLike(d);if(domestic&&!hasDomesticRoster(d)){const route=d.structure?.roster?.domesticTeamRoute||'university';if(route==='none')return '';const school=t?.fullName||name(t),href='university-team.html?school='+encodeURIComponent(school)+'&view=roster';return `<a class="kvl-team-roster-link" href="${esc(href)}">등록 선수명단 보기</a>`;}const a=rosterAction(d,t);return a.href?`<a class="kvl-team-roster-link" data-team-roster="${esc(code(t))}" href="${esc(a.href)}">등록 선수명단 보기</a>`:'<button class="kvl-team-roster-link" type="button" disabled>등록 선수명단 미제공</button>';}
function rosterIdentity(d,t,content){const a=rosterAction(d,t);return a.href?`<a class="kvl-team-results-identity is-link" data-team-roster="${esc(code(t))}" href="${esc(a.href)}" aria-label="${esc(name(t))} 등록 선수명단">${content}</a>`:`<div class="kvl-team-results-identity">${content}</div>`;}
function rosterRoute(teamCode,{push=false,scroll=false}={}){
 const u=new URL(location.href);u.searchParams.set('view','rosters');u.searchParams.set('team',teamCode);u.searchParams.delete('date');if(scroll)u.hash='team-roster';
 history[push?'pushState':'replaceState'](null,'',u.pathname+u.search+u.hash);
}
function markRosterSelection(root,teamCode){
 qa('[data-team-code]',root).forEach(btn=>{const active=btn.dataset.teamCode===teamCode;btn.classList.toggle('is-active',active);if(btn.hasAttribute('aria-expanded'))btn.setAttribute('aria-expanded',String(active));if(active){btn.setAttribute('aria-current','true');btn.setAttribute('aria-pressed','true');}else{btn.removeAttribute('aria-current');btn.setAttribute('aria-pressed','false');}});
}
function positionRoster(d,teamCode){
 if(!hasDomesticRoster(d))return;
 const participants=q('[data-kvl-component="participants"]'),roster=q('[data-kvl-component="roster"]');
 if(!roster||!participants)return;
 const selected=qa('[data-team-code]',participants).find(el=>el.dataset.teamCode===teamCode);
 if(selected&&d.structure?.roster?.placement!=='below-participants'&&window.matchMedia('(max-width:680px)').matches)selected.after(roster);else participants.after(roster);
 roster.hidden=Boolean(selected?.hidden);
}
function selectRosterTeam(d,teamCode,{push=false,scroll=false}={}){
 const t=window.KVLCompetitionDataV2.participant(d,teamCode),action=rosterAction(d,t);if(!t||!action.available)return false;
 if(action.mode!=='full'){location.href=action.href;return true;}
 rosterRoute(teamCode,{push,scroll});const root=q('[data-kvl-component="participants"]');if(root)markRosterSelection(root,teamCode);renderRoster(d,teamCode);positionRoster(d,teamCode);window.KVLCompetitionTemplateV2?.applyView();
 if(scroll)requestAnimationFrame(()=>q('#team-roster')?.scrollIntoView({block:'start'}));return true;
}
function bindInternalRosterLinks(d,root){
 qa('[data-team-roster]',root).forEach(a=>{const t=window.KVLCompetitionDataV2.participant(d,a.dataset.teamRoster),action=rosterAction(d,t);if(action.available&&action.mode==='full')a.onclick=e=>{e.preventDefault();selectRosterTeam(d,t.code,{push:true,scroll:true});};});
}
const groupLabel=g=>String(g||'').endsWith('조')?String(g):String(g)+'조';
const schoolMark=n=>String(n||'').replace(/대학교/g,'').replace(/대$/,'').replace(/\s+/g,'').slice(0,2)||'?';
const shortDate=v=>String(v||'').slice(5).replace('-','.');

function cfg(d){
  return {
    labels:{
      groupsTab:d.structure?.labels?.groupsTab||'조별순위',
      groupsKpi:d.structure?.labels?.groupsKpi||'조 편성',
      groupsKpiUnit:d.structure?.labels?.groupsKpiUnit||'개 조',
      knockoutKpi:d.structure?.labels?.knockoutKpi||'결선 진출',
      standingsTitle:d.structure?.labels?.standingsTitle||'조별순위',
      standingsEyebrow:d.structure?.labels?.standingsEyebrow||'POOL & COMBINED STANDINGS',
      knockoutTitle:d.structure?.labels?.knockoutTitle||'최종순위',
      participantsTitle:d.structure?.labels?.participantsTitle||'참가국'
    },
    calendar:d.structure?.calendar!==false,
    schedule:d.structure?.schedule||{},
    standings:d.structure?.standings||{mode:'pools-combined'},
    knockout:d.structure?.knockout||{mode:'bracket-8'},
    participants:d.structure?.participants||{mode:'groups'},
    roster:d.structure?.roster||{mode:'full'}
  };
}

function applyVisualBaseline(d){
  const body=document.body;
  body.removeAttribute('data-avc-gender');
  body.classList.remove('kvl1180-women-template');
  body.dataset.kvlVisualBaseline='avc-validated';
}

function applyStructureLabels(d){
  const c=cfg(d);
  txt(q('.kvl1180-tabs [data-view="groups"]'),c.labels.groupsTab);
  txt(q('[data-kvl-label="groups-kpi"]'),c.labels.groupsKpi);
  txt(q('[data-kvl-unit="group-count"]'),c.labels.groupsKpiUnit);
  txt(q('[data-kvl-label="knockout-kpi"]'),c.labels.knockoutKpi);
  txt(q('[data-kvl-label="standings-title"]'),c.labels.standingsTitle);
  txt(q('[data-kvl-label="standings-eyebrow"]'),c.labels.standingsEyebrow);
  txt(q('[data-kvl-label="knockout-title"]'),c.labels.knockoutTitle);
  txt(q('[data-kvl-label="participants-title"]'),c.labels.participantsTitle);
  const domestic=isDomesticLike(d);
  txt(q('.kvl1180-tabs [data-view="rosters"]'),domestic?(c.labels.participantsTitle||'참가팀'):'참가국');
  txt(q('[data-kvl="schedule-note"]'),d.scheduleNote||'한국시간(KST)');
  txt(q('[data-kvl="standings-note"]'),d.standingsNote||'공식 결과 기준');
  txt(q('[data-kvl="groups-status"]'),d.standingsStatus||d.standingsNote||'공식 결과 기준');
  txt(q('[data-kvl="standings-rule"]'),d.standingsRule||'승리 경기 수 → 승점 → 세트 득실비 → 점수 득실비 순으로 적용합니다.');
  txt(q('[data-kvl="participants-status"]'),d.teamCount?`${d.teamCount}${domestic?'팀':'개국'}`:(domestic?'참가팀':'참가국'));
  txt(q('[data-kvl="bracket-title"]'),c.knockout.title||'결선 토너먼트');
  if(c.knockout.statusLabel)txt(q('[data-kvl="knockout-status"]'),c.knockout.statusLabel);
  if(c.knockout.note)txt(q('.kvl1180-knockout-subhead>p'),c.knockout.note);
  const finalBlock=q('.kvl1180-final-block');if(finalBlock)finalBlock.hidden=c.knockout.showFinalRanking===false;
  txt(q('[data-kvl="meaning-eyebrow"]'),d.meaning?.eyebrow||'ROAD TO THE WORLD');
  txt(q('[data-kvl="meaning-title"]'),d.meaning?.title||'대회 의미 · 국제 진출권');
  txt(q('[data-kvl="meaning-note"]'),d.meaning?.note||'대회별 공식 규정과 확정 결과만 표시합니다.');
  const women=q('[data-gender-link="women"]');
  if(women){const disabled=!d.genderLinks?.women;women.classList.toggle('is-disabled',disabled);if(disabled)women.setAttribute('aria-disabled','true');else women.removeAttribute('aria-disabled');}
}

function bindKpis(d){
  const targets=[d.structure?.kpiTargets?.participants||viewUrl('rosters',{team:d.focusTeamCode}),viewUrl('groups'),viewUrl('schedule'),viewUrl('knockout')];
  qa('.kvl1180-view[data-view="overview"] .kvl1180-kpis .kvl1180-kpi:not(.is-venue)').forEach((card,i)=>{
    const target=targets[i];if(!target)return;
    card.dataset.kvlTarget=target;card.tabIndex=0;card.setAttribute('role','link');
    card.onclick=()=>{location.href=target;};
    card.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();location.href=target;}};
  });
}

function qualificationIcon(cls){return cls==='is-la'?'medal':cls==='is-wc'?'world':'bars';}
function renderQualifications(d){
  const root=q('[data-kvl-component="qualifications"]'),section=q('[data-kvl-section="qualifications"]');if(!root)return;
  const items=d.qualifications||[];if(section){section.hidden=!items.length;section.dataset.kvlEmpty=String(!items.length);}
  root.innerHTML=items.map((x,i)=>{
    const cls=x.className||(['is-la','is-wc','is-wr'][i]||'is-wr'),teams=d.status==='upcoming'?[]:(x.resultTeams||[]).filter(Boolean),has=teams.length>0,icon=qualificationIcon(cls);
    return `<article class="kvl1180-stake ${esc(cls)} ${has?'has-confirmed-result':''}"><div class="kvl1180-stake-top"><span class="kvl1180-stake-brand"><svg class="kvl1180-icon is-solid"><use href="#kvl-icon-${icon}-solid"/></svg>${esc(x.brand||'대회 규정')}</span><span class="kvl1180-pill">${esc(x.pill||'공식 기준')}</span></div><h3>${esc(x.title||'공식 규정')}</h3><p>${esc(x.description||'')}</p>${has?`<div class="kvl1180-stake-confirmed"><strong>${esc(x.resultLabel||'대회 결과')}</strong><span>${esc(teams.join(' · '))}</span></div>`:''}<div class="kvl1180-stake-foot">${esc(x.foot||'')}</div></article>`;
  }).join('');
}

function renderCalendar(d){
  const root=q('[data-kvl-component="calendar"]'),section=q('[data-kvl-section="calendar"]');if(!root)return;
  if(section)section.dataset.kvlEmpty=String(!cfg(d).calendar);if(!cfg(d).calendar){if(section)section.hidden=true;return;}else if(section)section.hidden=false;
  if(window.KVLMatchCalendarV1){window.KVLMatchCalendarV1.mount(root,d,{scheduleUrl:date=>viewUrl('schedule',{date}),teamUrl:team=>viewUrl('team',{team})});return;}
  const list=(d.matches||[]).filter(m=>!isNotRequired(m)).sort((a,b)=>`${date(a)}T${time(a)}`.localeCompare(`${date(b)}T${time(b)}`));
  const months=[...new Set(list.map(m=>date(m).slice(0,7)).filter(Boolean))].sort();
  if(!months.length){root.innerHTML='<div class="kvl1180-schedule-empty">공식 일정 발표 후 월간 달력을 표시합니다.</div>';return;}
  root.innerHTML=months.map(ym=>{
    const [y,mo]=ym.split('-').map(Number),first=new Date(y,mo-1,1).getDay(),days=new Date(y,mo,0).getDate(),map=new Map(),cells=[];
    list.filter(m=>date(m).startsWith(ym)).forEach(m=>{const dt=date(m);if(!map.has(dt))map.set(dt,[]);map.get(dt).push(m);});
    for(let i=0;i<first;i++)cells.push('<div class="kvl1180-day is-empty"></div>');
    for(let day=1;day<=days;day++){
      const dt=`${ym}-${String(day).padStart(2,'0')}`,games=(map.get(dt)||[]).sort((a,b)=>time(a).localeCompare(time(b)));
      if(!games.length){cells.push(`<div class="kvl1180-day"><span class="kvl1180-date">${day}</span></div>`);continue;}
      const rows=games.map(m=>{const s=score(m);return `<span class="kvl1180-cal-game"><span class="kvl1180-cal-time">${esc(time(m)||'미정')}</span><span class="kvl1180-cal-match"><span class="kvl1180-cal-team">${esc(name(m.home))}</span><b>vs</b><span class="kvl1180-cal-team">${esc(name(m.away))}</span>${s?`<span class="kvl1180-cal-score">${s.home}-${s.away}</span>`:''}</span></span>`;}).join('');
      cells.push(`<div class="kvl1180-day has-match"><a href="${esc(viewUrl('schedule',{date:dt}))}"><span class="kvl1180-date">${day}</span><span class="kvl1180-games">${rows}</span></a></div>`);
    }
    while(cells.length%7)cells.push('<div class="kvl1180-day is-empty"></div>');
    return `<section class="kvl1180-calendar"><div class="kvl1180-calendar-title">${y}년 ${mo}월</div><div class="kvl1180-calendar-week">${WEEK.map(w=>`<span>${w}</span>`).join('')}</div><div class="kvl1180-calendar-grid">${cells.join('')}</div></section>`;
  }).join('');
}

function stages(d){const x=d.structure?.schedule?.stages;if(Array.isArray(x)&&x.length){const post=d.structure?.knockout?.mode==='pro-postseason'?['준플레이오프','플레이오프','챔피언결정전'].filter(s=>(d.matches||[]).some(m=>stage(m)===s)):[];return [...new Set([...x,...post])];}return ['전체',...[...new Set((d.matches||[]).map(stage).filter(Boolean))]];}
function setLine(m){const s=score(m);if(!s?.sets?.length)return s&&isDomesticLike(data())?'<span class="kvl1180-set-points-pending">세트별 득점 확인 중</span>':'';return s.sets.map(x=>{const hv=x?.home??x?.[0],av=x?.away??x?.[1];if(hv===null||hv===undefined||hv===''||av===null||av===undefined||av==='')return '';const h=Number(hv),a=Number(av);return Number.isFinite(h)&&Number.isFinite(a)?`<span>${h}-${a}</span>`:'';}).filter(Boolean).join('');}
function side(t,pos){const p=participant(t)||t,domestic=isDomesticLike(data()),asset=logo(p),mark=isRegional(data())?regionMark(p,'kvl1180-inline-logo'):asset?`<span class="kvl1180-inline-logo">${teamLink(p,`<img src="${esc(asset)}" alt="${esc(name(p))} 엠블럼" loading="lazy">`,'kvl-team-flag-link')}</span>`:`<span class="kvl1180-inline-logo kvl1180-seed-icon ${domestic?'is-school-mark':''}">${esc(domestic?schoolMark(name(p)):code(p)||'?')}</span>`,english=domestic?'':(en(p)||code(p)),copy=`<span class="kvl1180-slot-copy"><strong>${teamLink(p)}</strong>${english?`<small>${teamLink(p,esc(english),'kvl-team-en-link')}</small>`:''}</span>`;return pos==='left'?`<span class="kvl1180-side is-left">${mark}${copy}</span>`:`<span class="kvl1180-side is-right">${copy}${mark}</span>`;}
function matchRow(m){
 const unused=isNotRequired(m),d=data(),domestic=isDomesticLike(d),state=d.structure?.presentationCategory==='pro-league'&&!unused?window.KVLCompetitionDataV2.matchSummaryState(m):null,s=unused?null:state?state.score:score(m);
 const shortVenue=domestic?venue(m).replace(/^고성군\s*/,''):venue(m);
 const metaDetail=domestic?[stage(m),pool(m)?groupLabel(pool(m)):'',shortVenue].filter(Boolean).join(' · '):'';
 const detail=domestic?'':[stage(m),pool(m)?groupLabel(pool(m)):'',venue(m),window.KVLCompetitionDataV2.localTimeLabel(m)].filter(Boolean).join(' · ');
 const timeText=unused?nonPlayReason(m):domestic?`${time(m)||'시간 미정'}`:`${time(m)||'시간 미정'} KST`;
 const note=unused?[nonPlayReason(m)+'로 경기를 진행하지 않습니다.',m.scoreNote].filter(Boolean).join(' '):m.scoreNote;
 return `<article data-match-id="${esc(mid(m))}"${unused?' data-match-state="not_required"':state?` data-match-state="${state.kind}"`:''} class="kvl1180-match-row ${[code(m.home),code(m.away)].includes(d.focusTeamCode)?'is-korea':''}"><div class="kvl1180-match-meta"><time>${esc(timeText)}</time>${metaDetail?`<span class="kvl1180-match-meta-detail">${esc(metaDetail)}</span>`:''}</div><div class="kvl1180-match-board">${side(m.home,'left')}<b class="kvl1180-score ${s||unused?'':'is-upcoming'}">${unused?'미실시':s?`${s.home}-${s.away}`:state&&state.kind!=='scheduled'?'—':'VS'}</b>${side(m.away,'right')}</div><div class="kvl1180-set-scores">${unused?'':state&&!state.finished?(state.sets||[]).map((p,i)=>`<span title="${i+1}세트" aria-label="${i+1}세트 ${p.home}-${p.away}">${p.home}-${p.away}</span>`).join(''):setLine(m)}</div>${state&&!state.finished&&state.kind!=='scheduled'?`<p class="kvl-live-observation"><b>${esc(state.label)}</b> · ${esc(state.detail)}</p>`:''}${note?`<p class="kvl-score-note">${esc(note)}</p>`:''}${detail?`<div class="kvl1180-match-detail">${esc(detail)}</div>`:''}</article>`;
}
function renderSchedule(d,scrollToDate=true){
  const filters=q('[data-kvl-component="schedule-filters"]'),summary=q('[data-kvl-component="schedule-summary"]'),root=q('[data-kvl-component="schedule-list"]');if(!root)return;
  const ss=stages(d);if(!ss.includes(runtime.stage))runtime.stage='전체';
  if(filters){filters.innerHTML=ss.map(s=>`<button type="button" data-stage="${esc(s)}" class="${s===runtime.stage?'is-active':''}">${esc(s)}</button>`).join('');qa('[data-stage]',filters).forEach(b=>b.onclick=()=>{runtime.stage=b.dataset.stage;runtime.pool='전체';renderSchedule(d);});}
  const poolRoot=q('[data-kvl-component="pool-filter"]');
  const pools=[...new Set((d.matches||[]).filter(m=>stage(m)===runtime.stage).map(m=>pool(m)).filter(Boolean))].sort((a,b)=>String(a).localeCompare(String(b),'en',{numeric:true,sensitivity:'base'}));
  if(poolRoot){poolRoot.hidden=!pools.length;poolRoot.innerHTML=pools.length?`<label>조 선택 <select aria-label="조 선택"><option>전체</option>${pools.map(g=>`<option>${esc(g)}</option>`).join('')}</select></label>`:'';const select=q('select',poolRoot);if(select){select.value=runtime.pool;select.onchange=()=>{runtime.pool=select.value;renderSchedule(d);};}}
  let list=(d.matches||[]).slice();if(runtime.pool!=='전체')list=list.filter(m=>pool(m)===runtime.pool);if(runtime.stage!=='전체')list=list.filter(m=>stage(m)===runtime.stage);list.sort((a,b)=>`${date(a)}T${time(a)}`.localeCompare(`${date(b)}T${time(b)}`));
  const unused=list.filter(isNotRequired).length,done=list.filter(m=>!isNotRequired(m)&&score(m)).length;if(summary)summary.innerHTML=`<strong>${esc(runtime.stage)}</strong><span>${list.length}경기 · 완료 ${done} · 예정 ${list.length-done-unused}${unused?' · 미실시 '+unused:''} · ${esc(d.timezoneSummary||'한국시간(KST)')}</span>`;
  const pending=d.status==='upcoming'&&!d.matches?.length&&d.structure?.schedule?.pendingLabel;
  if(pending&&summary)summary.innerHTML=`<strong>${esc(pending)}</strong>`;
  root.innerHTML=pending?`<div class="kvl1180-schedule-empty">${esc(d.scheduleNote||pending)}</div>`:matchGroups(list,'schedule');
  const wanted=new URLSearchParams(location.search).get('date'),el=wanted?document.getElementById(`date-${wanted}`):null;if(el&&scrollToDate)requestAnimationFrame(()=>el.scrollIntoView({block:'start'}));
}

function matchGroups(list,prefix){
 const groups=new Map();list.forEach(m=>{const dt=date(m)||'미정';if(!groups.has(dt))groups.set(dt,[]);groups.get(dt).push(m);});
 return [...groups.entries()].map(([dt,games])=>`<section id="${prefix==='schedule'?'date':prefix+'-date'}-${esc(dt)}" class="kvl1180-date-group"><header class="kvl1180-date-head"><div class="kvl1180-date-title"><strong>${esc(fmtDate(dt))}</strong><span>${esc([...new Set(games.map(stage))].join(' · '))}</span></div><span>${games.length}경기</span></header><div>${games.map(matchRow).join('')}</div></section>`).join('')||'<div class="kvl1180-schedule-empty">선택한 조건의 경기가 없습니다.</div>';
}
function teamRecordStats(d,list,teamCode){
 const unfinished=new Set(['upcoming','scheduled','active','live','in_progress','cancelled','postponed','예정','진행중','취소','연기']);
 const done=list.filter(m=>{const s=score(m);return s&&Number.isInteger(s.home)&&Number.isInteger(s.away)&&s.home>=0&&s.away>=0&&s.home!==s.away&&!unfinished.has(String(m.status||'').toLowerCase());});
 const wins=done.filter(m=>{const s=score(m);return window.KVLCompetitionDataV2.participant(d,m.home)?.code===teamCode?s.home>s.away:s.away>s.home;}).length;
 return {total:list.length,played:done.length,wins,losses:done.length-wins,rate:done.length?(wins/done.length*100).toFixed(1):null};
}
function teamPreliminaryScope(d,list){
 const settings=d.structure?.teamResults||{},configured=settings.preliminaryStages,knockout=new Set(['QF','SF','FINAL','BRONZE','3RD']);
 const eligible=m=>!knockout.has(round(m));
 if(Array.isArray(configured))return {state:configured.length?'available':'none',matches:list.filter(m=>eligible(m)&&configured.includes(stage(m)))};
 const pools=d.standings?.pools||[];
 if(pools.length){
  // Same preliminary membership boundary as domesticOverallRows. A later
  // round-robin pool (e.g. U-league's six-team league) is not preliminary.
  const membership=new Map();pools.forEach(p=>(p.rows||[]).forEach(r=>membership.set(code(r.team),p.id||String(p.title||'').replace(/조$/,''))));
  return {state:'available',matches:list.filter(m=>eligible(m)&&pool(m)&&[m.home,m.away].every(t=>membership.get(window.KVLCompetitionDataV2.participant(d,t)?.code)===pool(m)))};
 }
 const labels=['예선','조별리그'],known=stages(d).some(s=>labels.includes(s))||(d.matches||[]).some(m=>labels.includes(stage(m)));
 const state=known?'available':d.structure?.standings?.mode==='none'||d.structure?.presentationCategory==='pro-league'?'none':'unknown';
 return {state,matches:known?list.filter(m=>eligible(m)&&labels.includes(stage(m))):[]};
}
function teamRecordSummary(d,t,list){
 const all=teamRecordStats(d,list,t.code),scope=teamPreliminaryScope(d,list),prelim=teamRecordStats(d,scope.matches,t.code),prelimLabel=d.structure?.teamResults?.preliminaryLabel||'예선';
 const metric=(key,label,value,unit,cls='',note='')=>`<article class="${cls}" data-team-record="${key}"><span>${esc(label)}</span><strong>${esc(value)}${unit?`<small>${esc(unit)}</small>`:''}</strong>${note?`<small class="kvl-team-record-detail">${esc(note)}</small>`:''}</article>`;
 const rate=(key,label,record,note)=>metric(key,label,record.rate??'—',record.rate===null?'':'%','is-rate',note);
 const prelimNote=scope.state==='none'?'해당 없음':scope.state==='unknown'?'단계 확인 중':prelim.played?`${prelim.wins}승 ${prelim.losses}패 · ${prelim.played}경기`:'완료 경기 없음';
 return `<div class="kvl-team-record-wrap"><div class="kvl-team-record-summary is-dual-rate" aria-label="${esc(name(t))} 대회 성적 요약">${metric('total','전체 경기',all.total,'경기')}${metric('wins','승',all.wins,'승','is-wins')}${metric('losses','패',all.losses,'패','is-losses')}${rate('preliminary','승률 ('+prelimLabel+')',prelim,prelimNote)}${rate('overall','승률 (전체)',all,all.played?`${all.wins}승 ${all.losses}패 · ${all.played}경기`:'완료 경기 없음')}</div><p class="kvl-team-record-note">등록 ${all.total}경기 · 완료 ${all.played}경기${all.total>all.played?' · 미완료 '+(all.total-all.played)+'경기':''} · 승·패와 승률은 완료 경기 기준</p></div>`;
}
function renderTeamResults(d){
 const root=q('[data-kvl-component="team-results"]');if(!root)return;
 const requested=new URLSearchParams(location.search).get('team'),t=window.KVLCompetitionDataV2.participant(d,requested);
 if(!t){root.innerHTML=`<div class="kvl1180-section-head"><div><p class="label">TEAM RESULTS</p><h2>국가별 경기결과</h2></div></div><p class="kvl1180-schedule-empty">이 대회에서 해당 참가국을 찾을 수 없습니다.</p><a class="kvl-team-roster-link" href="${esc(viewUrl('schedule'))}">전체 경기일정 보기</a>`;return;}
 const list=(d.matches||[]).filter(m=>[m.home,m.away].some(side=>window.KVLCompetitionDataV2.participant(d,side)?.code===t.code)).sort((a,b)=>(date(a)+time(a)).localeCompare(date(b)+time(b))),done=list.filter(m=>score(m)),wins=done.filter(m=>{const s=score(m);return window.KVLCompetitionDataV2.participant(d,m.home)?.code===t.code?s.home>s.away:s.away>s.home;}).length,losses=done.length-wins,pending=list.length-done.length,winRate=done.length?(wins/done.length*100).toFixed(1):'0.0',domestic=isDomesticLike(d);
 const identity=`${isRegional(d)?regionMark(t):logo(t)?`<img src="${esc(logo(t))}" alt="${esc(name(t))} 엠블럼">`:''}<div><p class="label">TEAM RESULTS · ${esc(t.code)}</p><h2>${esc(profileName(t))} 경기결과</h2>${en(t)?`<p class="kvl-team-results-en">${esc(en(t))}</p>`:''}<p class="kvl-team-competition">${esc(d.displayName)}</p></div>`;
 const recordSummary=(domestic&&d.structure?.presentation==='domestic-home-v2')||d.structure?.teamResults?.summary==='record';
 const summary=recordSummary?teamRecordSummary(d,t,list):domestic?`<div class="kvl-team-record-wrap"><div class="kvl-team-record-summary" aria-label="${esc(name(t))} 대회 성적 요약"><article><span>전체 경기</span><strong>${list.length}<small>경기</small></strong></article><article class="is-wins"><span>승</span><strong>${wins}<small>승</small></strong></article><article class="is-losses"><span>패</span><strong>${losses}<small>패</small></strong></article><article class="is-rate"><span>승률</span><strong>${winRate}<small>%</small></strong></article></div>${pending?`<p class="kvl-team-record-note">완료 ${done.length}경기 · 예정 ${pending}경기 · 한국시간(KST)</p>`:`<p class="kvl-team-record-note">전체 일정 완료 · 한국시간(KST)</p>`}</div>`:`<div class="kvl1180-schedule-summary"><strong>${esc(name(t))} · 전체 ${list.length}경기</strong><span>완료 ${done.length} · ${wins}승 ${losses}패 · 예정 ${pending} · 한국시간(KST)</span></div>`;
 root.innerHTML=`<div class="kvl1180-section-head kvl-team-results-head">${rosterIdentity(d,t,identity)}<div class="kvl-team-actions">${rosterButton(d,t)}<a href="${esc(viewUrl('schedule'))}">전체 경기일정 보기</a></div></div>${summary}<div class="kvl1180-schedule-list">${matchGroups(list,'team')}</div>`;
 bindInternalRosterLinks(d,root);
 window.KVLDomesticHomeV2?.enhanceTeamCalendar?.(d);
}

function statusOf(r){if(r.status==='host-qualified')return {label:r.statusLabel||'개최국 진출',cls:'is-qualified'};if(r.status==='qualified')return {label:r.statusLabel||'결선 진출',cls:'is-qualified'};if(r.status==='out'||r.status==='eliminated')return {label:r.statusLabel||'예선 종료',cls:'is-out'};return {label:r.statusLabel||'',cls:''};}
function teamCell(t,cls){const p=resolveTeam(t),domestic=isDomesticLike(data()),english=domestic?'':(en(p)||code(p)),textOnly=domestic&&!logo(p)?' is-text-only':'';return `<span class="${cls}${textOnly}">${logo(p)?teamLink(p,`<img src="${esc(logo(p))}" alt="${esc(name(p))} 엠블럼" loading="lazy">`,'kvl-team-flag-link'):''}<span class="${cls}-copy"><strong>${teamLink(p)}</strong>${english?`<small>${teamLink(p,esc(english),'kvl-team-en-link')}</small>`:''}</span></span>`;}
function poolRow(r){const st=statusOf(r),t=r.team||{},domestic=isDomesticLike(data()),p=participant(t)||t,team=domestic&&familyOf(data())!=='pro'&&data().structure?.presentationCategory!=='pro-cup'?`<span class="kvl1180-pool-team kvl1180-pool-team-text"><span class="kvl1180-pool-team-copy"><strong>${teamLink(p)}</strong></span></span>`:teamCell(t,'kvl1180-pool-team');return `<div class="kvl1180-pool-row ${st.cls}"><span class="kvl1180-pool-rank">${esc(r.rank??'-')}</span>${team}<span class="kvl1180-pool-w">${esc(r.wins??'-')}</span><span class="kvl1180-pool-l">${esc(r.losses??'-')}</span><span class="kvl1180-pool-pts">${esc(r.points??'-')}</span><span class="kvl1180-pool-ratio">${esc(r.setRatio??'-')}</span><span class="kvl1180-pool-ratio">${esc(r.pointRatio??'-')}</span>${data().structure?.audience==='school'?`<div class="kvl-school-pool-stats"><span><small>승점</small><b>${esc(r.points??'-')}</b></span><span><small>세트 득실비</small><b>${esc(r.setRatio??'-')}</b></span><span><small>점수 득실비</small><b>${esc(r.pointRatio??'-')}</b></span></div>`:''}</div>`;}
function poolCard(p){const rows=p.rows||[],domestic=isDomesticLike(data());return `<article class="kvl1180-pool-card"><header class="kvl1180-pool-card-head"><strong>${esc(p.title||`${p.id||''}조`)}</strong><span>${rows.length}${domestic?'팀':'개국'}${p.matchCount!==undefined?' · '+esc(p.matchCount)+'경기':''}</span></header><div class="kvl1180-pool-table-head"><span>순위</span><span>${domestic?'팀':'국가'}</span><span>승</span><span>패</span><span>승점</span><span class="kvl-ratio-head"><b>세트</b><small>득실비</small></span><span class="kvl-ratio-head"><b>점수</b><small>득실비</small></span></div>${rows.map(poolRow).join('')}${p.venueLabel?`<p class="kvl1180-pool-venue">${esc(p.venueLabel)}</p>`:''}</article>`;}
function poolRankLabel(d,r){const pools=d.standings?.pools||[];for(const p of pools){const found=(p.rows||[]).find(x=>code(x.team)===code(r.team));if(found)return `${groupLabel(p.id||String(p.title||'').replace('조',''))} ${found.rank==null?'순위 미정':found.rank+'위'}`;}return r.rank==null?'순위 미정':`예선 ${r.rank}위`;}
function qfPair(d,r,c){if(c.mode==='single-league'||r.status!=='qualified')return '';if(r.pairingLabel)return String(r.pairingLabel);const m=(d.matches||[]).find(m=>round(m)==='QF'&&[code(m.home),code(m.away)].includes(code(r.team)));if(!m)return '';const other=code(m.home)===code(r.team)?m.away:m.home,rows=d.standings?.combinedRows||[],opponent=rows.find(x=>code(x.team)===code(other));return r.rank!=null&&opponent?.rank!=null?`${r.rank}-${opponent.rank}`:'';}
function showStandingsStatus(c){return c.mode!=='single-league'||c.showStatus!==false;}
function mobileRecordSummary(c){return c.mode==='single-league'&&c.showStatus===false&&c.mobileStats==='wins-losses-points';}
function combinedRow(d,r,c){const st=statusOf(r),t=resolveTeam(r.team||{},d),pool=c.mode==='single-league'?(r.statusLabel||(r.rank==null?'개막 전':`${r.rank}위`)):poolRankLabel(d,r),pair=qfPair(d,r,c);return `<div class="kvl1180-combined-row ${st.cls}"><span class="kvl1180-combined-rank">${r.rank==null?'-':esc(r.rank)+'위'}</span>${teamCell(t,'kvl1180-combined-team')}${showStandingsStatus(c)?`<span class="kvl1180-combined-pool">${esc(pool)}</span>`:''}<span class="kvl1180-combined-stat">${esc(r.wins??'-')}</span><span class="kvl1180-combined-stat">${esc(r.losses??'-')}</span><span class="kvl1180-combined-stat">${esc(r.points??'-')}</span><span class="kvl1180-combined-stat">${esc(r.setRatio??'-')}</span><span class="kvl1180-combined-stat">${esc(r.pointRatio??'-')}</span><span><b class="kvl1180-combined-result ${st.cls}">${esc(st.label||'')}</b>${pair?`<small class="kvl1180-qf-pairing">${esc(pair)}</small>`:''}</span></div>`;}
function mobileCombinedLine(d,r,c){
  const st=statusOf(r),t=resolveTeam(r.team||{},d),pair=qfPair(d,r,c),compact=mobileRecordSummary(c),rankLabel=c.mode==='single-league'?(r.statusLabel||(r.rank==null?'개막 전':`${r.rank}위`)):poolRankLabel(d,r);
  const result=`<span class="kvl-shared-combined-result ${st.cls}"><b>${esc(st.label||'')}</b>${pair?`<small>${esc(pair)}</small>`:''}</span>`;
  const stats=compact?[r.wins??'-',r.losses??'-',r.points??'-']:[`${r.wins??'-'}승`,r.points??'-',r.setRatio??'-',r.pointRatio??'-'];
  return `<div class="kvl-shared-combined-line ${code(t)===d.focusTeamCode?'is-korea':''}"><span class="kvl-shared-combined-identity ${isDomesticLike(d)&&!logo(t)?'is-text-only':''}"><span class="kvl-shared-combined-rank">${r.rank==null?'-':esc(r.rank)+'위'}</span>${logo(t)?`<span class="kvl-shared-combined-flag"><img src="${esc(logo(t))}" alt="${esc(name(t))} 엠블럼"></span>`:''}<strong class="kvl-shared-combined-team">${teamLink(t)}</strong>${compact?result:''}</span>${compact?'':result}${stats.map(v=>`<span class="kvl-shared-combined-stat">${esc(v)}</span>`).join('')}${showStandingsStatus(c)?`<span class="kvl-shared-combined-stat">${esc(rankLabel)}</span>`:''}</div>`;
}
function overallRatioValue(v){const s=String(v??'').trim().toUpperCase();if(s==='MAX')return Number.POSITIVE_INFINITY;const n=Number(v);return Number.isFinite(n)?n:Number.NEGATIVE_INFINITY;}
function domesticOverallRows(d){
  const pools=d.standings?.pools||[],stats=new Map();
  const ensure=(team,poolId,fallback={})=>{
    const key=code(team);if(!key)return null;
    if(!stats.has(key))stats.set(key,{team,poolId,wins:0,losses:0,games:0,setWins:0,setLosses:0,pointsFor:0,pointsAgainst:0,hasPointData:false,fallback});
    return stats.get(key);
  };
  pools.forEach(p=>(p.rows||[]).forEach(r=>ensure(r.team,p.id||String(p.title||'').replace(/조$/,''),r)));
  (d.matches||[]).filter(m=>pool(m)&&score(m)).forEach(m=>{
    const s=score(m),poolId=pool(m),home=stats.get(code(m.home)),away=stats.get(code(m.away));
    // Count only games within the preliminary pool recorded in the standings.
    // Later round-robin stages (e.g. U-league's six-team league) also have a pool.
    if(!home||!away||home.poolId!==poolId||away.poolId!==poolId||['QF','SF','FINAL','BRONZE','3RD'].includes(round(m)))return;
    home.games++;away.games++;
    if(s.home>s.away){home.wins++;away.losses++;}else if(s.away>s.home){away.wins++;home.losses++;}
    home.setWins+=s.home;home.setLosses+=s.away;away.setWins+=s.away;away.setLosses+=s.home;
    (s.sets||[]).forEach(set=>{
      const hp=Number(set?.home??set?.[0]),ap=Number(set?.away??set?.[1]);if(!Number.isFinite(hp)||!Number.isFinite(ap))return;
      home.pointsFor+=hp;home.pointsAgainst+=ap;away.pointsFor+=ap;away.pointsAgainst+=hp;home.hasPointData=true;away.hasPointData=true;
    });
  });
  const rows=[...stats.values()].map(x=>{
    const fb=x.fallback||{},wins=x.games?x.wins:(Number(fb.wins)||0),losses=x.games?x.losses:(Number(fb.losses)||0),games=x.games||(wins+losses),winRate=games?wins/games:0;
    const setRatio=x.games?(x.setLosses===0?(x.setWins>0?'MAX':'-'):(x.setWins/x.setLosses).toFixed(3)):(fb.setRatio??'-');
    const pointRatio=x.hasPointData?(x.pointsAgainst===0?(x.pointsFor>0?'MAX':'-'):(Math.round(x.pointsFor*1000/x.pointsAgainst)/1000).toFixed(3)):(fb.pointRatio??'-');
    return {...fb,team:x.team,poolId:x.poolId,games,wins,losses,winRate,winRateLabel:games?`${(winRate*100).toFixed(1)}%`:'-',setRatio,pointRatio};
  });
  rows.sort((a,b)=>b.winRate-a.winRate||overallRatioValue(b.setRatio)-overallRatioValue(a.setRatio)||overallRatioValue(b.pointRatio)-overallRatioValue(a.pointRatio));
  let previousKey=null,rank=0;
  rows.forEach((r,i)=>{
    const key=[r.winRate,overallRatioValue(r.setRatio),overallRatioValue(r.pointRatio)].join('|');
    if(key!==previousKey){rank=i+1;previousKey=key;}
    r.overallRank=rank;
  });
  return rows;
}
function domesticOverallTeam(t){const p=participant(t)||t;return `<span class="kvl1180-combined-team is-domestic-text"><span class="kvl1180-combined-team-copy"><strong>${teamLink(p)}</strong></span></span>`;}
function domesticOverallQualified(r){return r?.status==='qualified'||r?.status==='host-qualified';}
function domesticOverallMobileLine(r){const raw=r.team||{},t=participant(raw)||raw,qualified=domesticOverallQualified(r);return `<div class="kvl-shared-combined-line ${qualified?'is-qualified':''}"><span class="kvl-shared-combined-identity"><span class="kvl-shared-combined-rank">${esc(r.overallRank??'-')}위</span><strong class="kvl-shared-combined-team">${teamLink(t)}</strong></span><span class="kvl-shared-combined-stat">${esc(groupLabel(r.poolId))}</span><span class="kvl-shared-combined-stat">${esc(r.games)}</span><span class="kvl-shared-combined-stat">${esc(r.wins??0)}</span><span class="kvl-shared-combined-stat">${esc(r.losses??0)}</span><span class="kvl-shared-combined-stat">${esc(r.winRateLabel)}</span><span class="kvl-shared-combined-stat">${esc(r.setRatio??'-')}</span><span class="kvl-shared-combined-stat">${esc(r.pointRatio??'-')}</span><span class="kvl-domestic-overall-result">${qualified?'<b class="kvl1180-combined-result is-qualified">진출</b>':''}</span></div>`;}
function domesticOverallBlock(d,rows,c){
  const title=c.overallTitle||'예선 종합순위';
  return `<section class="kvl1180-combined-block is-domestic-overall"><div class="kvl1180-combined-head"><div><p class="label">PRELIMINARY OVERALL</p><h3>${esc(title)}</h3></div><p>승률 → 세트 득실비 → 점수 득실비</p></div><div class="kvl1180-combined-table"><div class="kvl1180-combined-table-head"><span>순위</span><span>팀</span><span>조</span><span>경기</span><span>승</span><span>패</span><span>승률</span><span>세트 득실비</span><span>점수 득실비</span><span>결과</span></div>${rows.map(r=>{const qualified=domesticOverallQualified(r);return `<div class="kvl1180-combined-row is-domestic-overall-row ${qualified?'is-qualified':''}"><span class="kvl1180-combined-rank">${esc(r.overallRank??'-')}위</span>${domesticOverallTeam(r.team||{})}<span class="kvl1180-combined-pool">${esc(groupLabel(r.poolId))}</span><span class="kvl1180-combined-stat">${esc(r.games)}</span><span class="kvl1180-combined-stat">${esc(r.wins??0)}</span><span class="kvl1180-combined-stat">${esc(r.losses??0)}</span><span class="kvl1180-combined-stat">${esc(r.winRateLabel)}</span><span class="kvl1180-combined-stat">${esc(r.setRatio??'-')}</span><span class="kvl1180-combined-stat">${esc(r.pointRatio??'-')}</span><span class="kvl-domestic-overall-result">${qualified?'<b class="kvl1180-combined-result is-qualified">진출</b>':''}</span></div>`;}).join('')}</div><div class="kvl-shared-combined-mobile is-domestic-overall-mobile"><div class="kvl-shared-combined-table"><div class="kvl-shared-combined-line is-head"><span class="kvl-shared-combined-identity"><span class="kvl-shared-combined-rank-head">순위</span><span class="kvl-shared-combined-country-head">팀</span></span><span>조</span><span>경기</span><span>승</span><span>패</span><span>승률</span><span>세트 득실비</span><span>점수 득실비</span><span>결과</span></div>${rows.map(domesticOverallMobileLine).join('')}</div></div><p class="kvl1180-groups-footnote">예선 종합순위는 조별 진출 순위와 별개인 K-Volley Lab 산출 순위입니다. 조별 경기 수가 다른 경우 승률을 우선 적용합니다.</p></section>`;
}

function combinedBlock(d,rows,c){const title=c.title||c.combinedTitle||(c.mode==='single-league'?'정규리그 순위':'예선 종합순위'),single=c.mode==='single-league',compact=mobileRecordSummary(c),domestic=isDomesticLike(d),eyebrow=single?'REGULAR SEASON STANDINGS':'PRELIMINARY OVERALL',summary=single?'정규리그 전체 순위 · 공식 결과 기준':'각 조 성적을 대회 규정에 따라 통합한 순위';return `<section class="kvl1180-combined-block ${single?'is-single-league':''} ${showStandingsStatus(c)?'':'is-status-hidden'} ${compact?'is-mobile-record-summary':''} ${single&&domestic?'is-domestic-single-league':''}"><div class="kvl1180-combined-head"><div><p class="label">${eyebrow}</p><h3>${esc(title)}</h3></div><p>${esc(summary)}</p></div><div class="kvl1180-combined-table"><div class="kvl1180-combined-table-head"><span>순위</span><span>${domestic?'팀':'국가'}</span>${showStandingsStatus(c)?`<span>${single?'상태':'조'}</span>`:''}<span>승</span><span>패</span><span>승점</span><span>세트 득실비</span><span>점수 득실비</span><span>결과</span></div>${rows.map(r=>combinedRow(d,r,c)).join('')}</div><div class="kvl-shared-combined-mobile"><div class="kvl-shared-combined-table"><div class="kvl-shared-combined-line is-head"><span class="kvl-shared-combined-identity"><span class="kvl-shared-combined-rank-head">순위</span><span class="kvl-shared-combined-country-head">${domestic?'팀':'국가'}${compact?' · 결과':''}</span></span>${compact?'<span>승</span><span>패</span><span>승점</span>':'<span>결과</span><span>승</span><span>승점</span><span>세트 득실비</span><span>점수 득실비</span>'}${showStandingsStatus(c)?`<span>${single?'상태':'조순위'}</span>`:''}</div>${rows.map(r=>mobileCombinedLine(d,r,c)).join('')}</div></div></section>`;}
function renderDomesticRuleCard(d,key,anchor){
  if(!anchor)return;
  const domestic=isDomesticLike(d),spec=d.domesticRules?.[key],selector=`[data-kvl-domestic-rule="${key}"]`;
  const existing=anchor.parentElement?.querySelector(selector);
  if(!domestic||!spec){if(existing)existing.remove();return;}
  const el=existing||document.createElement('aside');el.className='kvl1180-domestic-rule-card';el.dataset.kvlDomesticRule=key;
  el.innerHTML=`<p><strong>${esc(spec.title||'대회 운영 기준')}</strong>${esc(spec.body||'')}</p>${spec.emphasis?`<b>${esc(spec.emphasis)}</b>`:''}${spec.note?`<small>${esc(spec.note)}</small>`:''}${spec.sourceUrl?`<a href="${esc(spec.sourceUrl)}" target="_blank" rel="noopener noreferrer">대회요강 원문 확인 →</a>`:''}`;
  if(!existing)anchor.insertAdjacentElement('afterend',el);
}

function combinedPendingBlock(c){const title=c.title||c.combinedTitle||'예선 종합순위';return `<section class="kvl1180-combined-block is-pending"><div class="kvl1180-combined-head"><div><p class="label">PRELIMINARY OVERALL</p><h3>${esc(title)}</h3></div><p>공식 결과 연결 상태</p></div><div class="kvl1180-schedule-empty">예선 종합순위는 공식 결과가 연결되는 즉시 이 위치에 표시됩니다.</div></section>`;}
function renderStandings(d){
  const root=q('[data-kvl-component="standings"]');if(!root)return;const c=cfg(d).standings,s=d.standings||{},domestic=isDomesticLike(d);
  if(c.mode==='none'){root.innerHTML=`<div class="kvl1180-schedule-empty">${esc(c.emptyMessage||'이 대회는 별도 예선 순위를 사용하지 않습니다.')}</div>`;return;}
  if(c.mode==='single-league'){root.innerHTML=combinedBlock(d,s.rows||[],c)+(window.KVLVLeagueMatrixV1?.render(d)||'');return;}
  const pools=s.pools||[],domesticOverall=domestic&&c.overall!==false&&pools.length>1?domesticOverallBlock(d,domesticOverallRows(d),c):'';
  const sharedCombined=c.combined===false?'':domesticOverall||(s.combinedRows?.length?combinedBlock(d,s.combinedRows,c):combinedPendingBlock(c));
  root.innerHTML=`<div class="kvl1180-pool-grid">${pools.map(poolCard).join('')}</div>${sharedCombined}`;
  renderDomesticRuleCard(d,'standings',root);
}

// A separate league phase must never reuse or mutate preliminary standings.
function kusfLeagueRows(matches){
  const stats=new Map(),ratio=(won,lost)=>lost?won/lost:won?Infinity:0;
  const ensure=t=>{const key=code(t);if(!key)return null;if(!stats.has(key))stats.set(key,{team:t,games:0,wins:0,losses:0,points:0,setWins:0,setLosses:0,pointsFor:0,pointsAgainst:0,pointData:true});return stats.get(key);};
  matches.forEach(m=>{
    const h=ensure(m.home),a=ensure(m.away),s=score(m);if(!h||!a||!s||s.home===s.away)return;
    h.games++;a.games++;h.setWins+=s.home;h.setLosses+=s.away;a.setWins+=s.away;a.setLosses+=s.home;
    const winner=s.home>s.away?h:a,loser=winner===h?a:h,five=Math.min(s.home,s.away)===2;
    winner.wins++;loser.losses++;winner.points+=five?2:3;loser.points+=five?1:0;
    if(s.sets.length!==s.home+s.away){h.pointData=false;a.pointData=false;}
    s.sets.forEach(set=>{const hp=Number(set.home??set[0]),ap=Number(set.away??set[1]);if(!Number.isFinite(hp)||!Number.isFinite(ap)){h.pointData=false;a.pointData=false;return;}h.pointsFor+=hp;h.pointsAgainst+=ap;a.pointsFor+=ap;a.pointsAgainst+=hp;});
  });
  const rows=[...stats.values()].map(r=>({...r,setValue:ratio(r.setWins,r.setLosses),pointValue:r.pointData?ratio(r.pointsFor,r.pointsAgainst):0}));
  const compare=(a,b)=>b.points-a.points||b.wins-a.wins||b.pointValue-a.pointValue||b.setValue-a.setValue;
  rows.sort(compare);
  // KUSF: after points, wins, point ratio and set ratio, use tied teams' games.
  for(let i=0;i<rows.length;){let end=i+1;while(end<rows.length&&!compare(rows[i],rows[end]))end++;
    if(end-i>1){const tied=rows.slice(i,end),codes=new Set(tied.map(r=>code(r.team))),mini=new Map(tied.map(r=>[code(r.team),{wins:0,pf:0,pa:0,sf:0,sa:0}]));
      matches.filter(m=>codes.has(code(m.home))&&codes.has(code(m.away))&&score(m)).forEach(m=>{const s=score(m),h=mini.get(code(m.home)),a=mini.get(code(m.away));h.wins+=s.home>s.away?1:0;a.wins+=s.away>s.home?1:0;h.sf+=s.home;h.sa+=s.away;a.sf+=s.away;a.sa+=s.home;s.sets.forEach(p=>{h.pf+=Number(p.home);h.pa+=Number(p.away);a.pf+=Number(p.away);a.pa+=Number(p.home);});});
      tied.sort((a,b)=>{const x=mini.get(code(a.team)),y=mini.get(code(b.team));return y.wins-x.wins||ratio(y.pf,y.pa)-ratio(x.pf,x.pa)||ratio(y.sf,y.sa)-ratio(x.sf,x.sa);});rows.splice(i,end-i,...tied);
    }i=end;
  }
  return rows.map((r,i)=>({...r,rank:i+1,setRatio:r.games?(Number.isFinite(r.setValue)?r.setValue.toFixed(3):'MAX'):'-',pointRatio:r.games&&r.pointData?(Number.isFinite(r.pointValue)?r.pointValue.toFixed(3):'MAX'):'-'}));
}
function renderLeagueStage(d){
  const anchor=q('#knockout .kvl1180-knockout-block'),existing=q('[data-kvl-league-stage]'),c=cfg(d).knockout.leagueStage;
  if(!anchor||c?.ranking!=='kusf'){existing?.remove();return;}
  const matches=(d.matches||[]).filter(m=>m.stage===c.stage),rows=kusfLeagueRows(matches);
  if(!rows.length){existing?.remove();return;}
  const done=matches.filter(m=>score(m)).length,complete=done===matches.length,qualified=new Set((d.matches||[]).filter(m=>round(m)==='SF').flatMap(m=>[code(m.home),code(m.away)])),count=c.advanceCount||4;
  const el=existing||document.createElement('section');el.className='kvl-league-stage';el.dataset.kvlLeagueStage=c.stage;el.setAttribute('aria-labelledby','kvl-league-stage-title');
  const cells=r=>[['경기',r.games],['승',r.wins],['패',r.losses],['승점',r.points],['세트 득실비',r.setRatio],['점수 득실비',r.pointRatio]].map(([label,value])=>`<td data-label="${label}">${esc(value)}</td>`).join('');
  const row=r=>{const advances=qualified.has(code(r.team)),result=advances?'4강 진출':complete?'리그 종료':'진행 중';return `<tr class="${advances?'is-qualified':''}" data-stage-team="${esc(code(r.team))}"><td class="kvl-league-rank">${r.rank}위</td><th scope="row" class="kvl-league-team">${teamLink(resolveTeam(r.team,d))}</th>${cells(r)}<td class="kvl-league-result"><span>${result}</span></td></tr>`;};
  const pairs=(d.matches||[]).filter(m=>round(m)==='SF').map(m=>[m.home,m.away].map(t=>{const r=rows.find(x=>code(x.team)===code(t));return `${r?r.rank+'위 ':''}${esc(name(resolveTeam(t,d)))}`;}).join(' <span>vs</span> '));
  el.innerHTML=`<ol class="kvl-league-flow" aria-label="결선 진출 과정"><li><span>조별 예선</span><small>각 조 상위 3팀 진출</small></li><li class="is-current"><span>${esc(c.stage)}</span><small>${rows.length}팀 · ${matches.length}경기</small></li><li><span>4강 · 결승</span><small>상위 ${count}팀 진출</small></li></ol><div class="kvl-league-head"><div><p class="label">FINAL SIX LEAGUE</p><h3 id="kvl-league-stage-title">${esc(c.stage)} ${complete?'최종순위':'현재 순위'}</h3></div><p>${rows.length}팀 · ${done}/${matches.length}경기 완료</p></div><div class="kvl-league-table-wrap"><table class="kvl-league-table" aria-labelledby="kvl-league-stage-title"><thead><tr><th scope="col">순위</th><th scope="col">팀</th><th scope="col">경기</th><th scope="col">승</th><th scope="col">패</th><th scope="col">승점</th><th scope="col">세트<br>득실비</th><th scope="col">점수<br>득실비</th><th scope="col">진출</th></tr></thead><tbody>${rows.map(row).join('')}</tbody></table></div><p class="kvl-league-note">6강리그 경기만 반영 · 승점 → 승리 경기 수 → 점수 득실비 → 세트 득실비 → 동률 팀 간 성적 순</p><div class="kvl-league-advance"><strong>상위 ${count}팀 → 준결승</strong><div>${pairs.length?pairs.map(p=>`<p>${p}</p>`).join(''):'<p>1위 vs 4위</p><p>2위 vs 3위</p>'}</div></div>`;
  if(!existing)anchor.before(el);
}
function renderFinal(d){
  const top=q('[data-kvl-component="final-top4"]');if(!top)return;
  if(d.structure?.knockout?.finalRankingTitle)txt(q('.kvl1180-final-block-head h3'),d.structure.knockout.finalRankingTitle);
  const rows=(d.status==='upcoming'?[]:(d.finalRanking||[]).filter(x=>d.status!=='active'||x.confirmed===true)).slice().sort((a,b)=>Number(a.rank)-Number(b.rank)).slice(0,4);
  const medal=r=>Number(r)===1?'🥇':Number(r)===2?'🥈':Number(r)===3?'🥉':'';
  const domestic=isDomesticLike(d);top.innerHTML=rows.map(x=>{const p=participant(x.code)||x,region=domestic&&d.structure?.audience==='comprehensive'?p.region||'':'',result=region&&String(x.result||'').endsWith(' · '+region)?x.result.slice(0,-(' · '+region).length):x.result,asset=logo(p),fallback=domestic?`<span class="kvl1180-final-flag is-text-mark"><b>${esc(schoolMark(x.team||name(p)))}</b></span>`:'<span class="kvl1180-final-flag is-pending">?</span>';return `<article data-final-rank="${esc(x.rank)}" class="kvl1180-final-card rank-${esc(x.rank)} ${Number(x.rank)===1?'is-champion':''}"><span class="kvl1180-final-rank" data-rank="${esc(x.rank)}">${medal(x.rank)?`<span class="kvl-final-medal" aria-hidden="true">${medal(x.rank)}</span>`:''}<b>${esc(x.rank)}위</b></span>${isRegional(d)?regionMark(p,'kvl1180-final-flag'):asset?`<span class="kvl1180-final-flag">${teamLink(p,`<img src="${esc(asset)}" alt="${esc(x.team||name(p)||'')} 엠블럼" loading="lazy">`,'kvl-team-flag-link')}</span>`:fallback}<div class="kvl1180-final-copy"><strong>${teamLink(p,esc(x.team||name(p)||'미정'))}</strong><small><span class="kvl-final-result">${esc(result||'')}</span>${x.qualification?`<span class="kvl-final-qualification">${esc(x.qualification)}</span>`:''}</small></div></article>`}).join('');
}
function seedMap(d){const map=new Map(),s=d.standings||{},rows=s.rows||s.combinedRows||[];rows.forEach(r=>{const t=r.team||{};[code(t),en(t),name(t)].filter(Boolean).forEach(k=>map.set(k,r.rank));});return map;}
function winner(m){const s=score(m);return !s||s.home===s.away?null:s.home>s.away?m.home:m.away;}
function bteam(m,key,seeds){const raw=key==='home'?m.home:m.away,t=participant(raw)||raw,domestic=isDomesticLike(data()),s=score(m),w=winner(m),wp=participant(w)||w,won=!!wp&&code(wp)===code(t),k=[code(t),en(t),name(t)].find(x=>seeds.has(x)),seed=k?seeds.get(k):null,sc=key==='home'?s?.home:s?.away,english=en(t)||code(t)||'대진',seedText=seed!=null&&Number.isFinite(Number(seed))&&round(m)==='QF'?`예선 ${seed}번 시드`:'',meta=domestic?[isRegional(data())?'':t.region,seedText].filter(Boolean).join(' · '):[english,seedText].filter(Boolean).join(' · '),mark=isRegional(data())?regionMark(t,'kvl1180-bracket-mark'):logo(t)?`<span class="kvl1180-bracket-mark">${teamLink(t,`<img src="${esc(logo(t))}" alt="${esc(name(t))} 엠블럼" loading="lazy">`,'kvl-team-flag-link')}</span>`:`<span class="kvl1180-bracket-mark is-path ${domestic?'is-school-mark':''}">${esc(domestic?schoolMark(name(t)):'?')}</span>`;return `<div class="kvl1180-bracket-team ${won?'is-winner':''}">${mark}<span class="kvl1180-bracket-copy"><strong>${teamLink(t)}</strong>${meta?`<small>${esc(meta)}</small>`:''}</span><b class="kvl1180-team-score">${sc??'-'}</b></div>`;}
function bsets(m){const s=score(m);if(!s?.sets?.length)return '';return `<div class="kvl1180-match-sets">${esc(s.sets.map(x=>`${x?.home??x?.[0]}-${x?.away??x?.[1]}`).join(' · '))}</div>`;}
function bbye(t,seeds,slot=''){if(!t)return '';const p=participant(t)||t,domestic=isDomesticLike(data()),asset=logo(p),k=[code(p),en(p),name(p)].find(x=>seeds.has(x)),seed=k?seeds.get(k):null,english=domestic?'':(en(p)||code(p)||''),mark=asset?`<span class="kvl1180-bracket-mark">${teamLink(p,`<img src="${esc(asset)}" alt="${esc(name(p))} 엠블럼" loading="lazy">`,'kvl-team-flag-link')}</span>`:`<span class="kvl1180-bracket-mark is-path ${domestic?'is-school-mark':''}">${esc(domestic?schoolMark(name(p)):'↗')}</span>`;if(domestic)return `<article class="kvl1180-match is-bye is-direct-entry"><div class="kvl1180-match-head"><strong>${esc(cfg(data()).knockout.byeLabel||'조 1위 추첨 배정')}${slot?` (${esc(slot)})`:''}</strong></div><div class="kvl1180-bracket-team is-winner">${mark}<span class="kvl1180-bracket-copy"><strong>${teamLink(p)}</strong></span></div><div class="kvl1180-direct-entry-foot">★ 준결승 자동 진출</div></article>`;return `<article class="kvl1180-match is-bye"><div class="kvl1180-match-head"><strong>준결승 직행</strong><span>${seed!=null?`예선 ${esc(seed)}위`:'직행'}</span></div><div class="kvl1180-bracket-team is-winner">${mark}<span class="kvl1180-bracket-copy"><strong>${teamLink(p)}</strong>${english?`<small>${esc(english)}</small>`:''}</span></div></article>`;}
function bmatch(m,label,seeds){if(!m)return '<article class="kvl1180-match"><div class="kvl1180-match-head"><strong>TBD</strong><span>일정 미정</span></div></article>';const place=venue(m);return `<article class="kvl1180-match"><div class="kvl1180-match-head"><strong>${esc(label)}</strong><span>${esc(shortDate(date(m)))} · ${esc(time(m)||'미정')} KST</span></div>${place?`<div class="kvl1180-bracket-venue">${esc(place)}</div>`:''}${bteam(m,'home',seeds)}${bteam(m,'away',seeds)}${bsets(m)}</article>`;}
function appendPlacementMatches(root,d,seeds){
  const items=(d.matches||[]).filter(m=>m?.placement===true).slice().sort((a,b)=>`${date(a)}T${time(a)}`.localeCompare(`${date(b)}T${time(b)}`));
  if(!items.length)return;
  const groups=new Map();items.forEach(m=>{const key=m.placementGroup||m.placementLabel||stage(m)||'순위결정전';if(!groups.has(key))groups.set(key,[]);groups.get(key).push(m);});
  root.insertAdjacentHTML('beforeend',`<section class="kvl1180-placement-block"><div class="kvl1180-knockout-subhead"><div><p class="label">CLASSIFICATION MATCHES</p><h3>순위결정전</h3></div><p>공식 발표된 일정·시간·경기장을 먼저 표시합니다.</p></div><div class="kvl1180-placement-groups">${[...groups.entries()].map(([label,matches])=>`<section class="kvl1180-placement-group"><h4>${esc(label)}</h4><div class="kvl1180-placement-matches">${matches.map((m,i)=>bmatch(m,m.bracketLabel||m.placementLabel||`${label} ${i+1}`,seeds)).join('')}</div></section>`).join('')}</div></section>`);
}
function proPostseasonTeam(p,entry){
  const known=p&&participant(p)&&name(p)!=='미정';
  return {html:known?teamLink(p,esc(name(p))):'진출팀 미정',name:known?name(p):'진출팀 미정',code:known?code(p):'',entry};
}
function proRegularComplete(d){
  // The full season remains active until the championship has been decided.
  // Preserve legacy completed seasons, but never override an explicit false.
  return d.regularSeasonComplete===true||(d.regularSeasonComplete==null&&d.status==='completed');
}
function proPostseasonSeed(d,rank){
  // A current regular-season rank is not a confirmed postseason seed.
  // Active-season pairings still come from the explicit series fixtures below.
  const row=proRegularComplete(d)?(d.standings?.rows||[]).find(r=>Number(r.rank)===rank):null;
  return proPostseasonTeam(row?resolveTeam(row.team,d):null,`정규리그 ${rank}위`);
}
function proQpoPointsGap(d){
  if(!proRegularComplete(d))return null;
  const rows=d.standings?.rows||[],third=rows.find(r=>Number(r.rank)===3),fourth=rows.find(r=>Number(r.rank)===4);
  return third&&fourth&&Number.isInteger(third.points)&&Number.isInteger(fourth.points)&&fourth.points>=0&&third.points>=fourth.points
    ?third.points-fourth.points:null;
}
function proSeriesOrdinal(m,fallback=0){
  const value=m?.seriesGame??Number(String(m?.round||'').match(/^([1-5])차전$/)?.[1]);
  return Number.isInteger(value)&&value>=1&&value<=5?value:fallback;
}
function proPeriodLabel(period){
  const start=period?.startDate,end=period?.endDate;
  if(!/^\d{4}-\d{2}-\d{2}$/.test(start||'')||!/^\d{4}-\d{2}-\d{2}$/.test(end||'')||start>end)return '';
  return start===end?start.replaceAll('-','.'):`${start.replaceAll('-','.')} ~ ${end.slice(5).replace('-','.')}`;
}
function proSeriesMatches(d,type){
  const groups={qpo:['QPO','WILDCARD','WC'],po:['PO','PLAYOFF','SF'],final:['FINAL','CHAMPIONSHIP','CHAMP']};
  const classify=m=>{
    const key=round(m),label=String(stage(m)).toUpperCase();
    for(const [kind,keys] of Object.entries(groups))if(keys.includes(key))return kind;
    if(/준(?:플레이오프|PO)|QPO|WILDCARD/.test(label))return 'qpo';
    if(/플레이오프|PLAYOFF|^PO(?:\s|$)/.test(label))return 'po';
    if(/챔피언|FINAL|CHAMP/.test(label))return 'final';
    return '';
  };
  return (d.matches||[]).filter(m=>classify(m)===type)
    .slice().sort((a,b)=>proSeriesOrdinal(a)&&proSeriesOrdinal(b)?proSeriesOrdinal(a)-proSeriesOrdinal(b):`${date(a)}T${time(a)}`.localeCompare(`${date(b)}T${time(b)}`));
}
function proSeriesResult(m){
  const sc=score(m);
  if(isNotRequired(m)||!sc||['scheduled','pending','live','in_progress','postponed','cancelled','canceled'].includes(String(m?.status||'').toLowerCase()))return null;
  return Number.isInteger(sc.home)&&Number.isInteger(sc.away)&&Math.max(sc.home,sc.away)===3&&Math.min(sc.home,sc.away)>=0&&Math.min(sc.home,sc.away)<3?sc:null;
}
function proSeriesScore(matches,leftCode,rightCode){
  let left=0,right=0;
  for(const m of matches){
    const sc=proSeriesResult(m);if(!sc)continue;
    const hc=code(resolveTeam(m.home)),ac=code(resolveTeam(m.away));
    const winner=sc.home>sc.away?hc:sc.away>sc.home?ac:'';
    if(leftCode&&winner===leftCode)left++;
    if(rightCode&&winner===rightCode)right++;
  }
  return {left,right};
}
function proSeriesTeams(left,right,matches){
  // A scheduled pairing is authoritative; keep seed order even when home/away flips.
  const first=matches.find(m=>participant(resolveTeam(m.home))&&participant(resolveTeam(m.away)));
  if(!first)return [left,right];
  const home=resolveTeam(first.home),away=resolveTeam(first.away);
  const reverse=left.code===code(away)||right.code===code(home);
  return [proPostseasonTeam(reverse?away:home,left.entry),proPostseasonTeam(reverse?home:away,right.entry)];
}
function proSeriesAdvancer(left,right,matches,winsNeeded,entry){
  const teams=proSeriesTeams(left,right,matches),wins=proSeriesScore(matches,teams[0].code,teams[1].code);
  const winner=wins.left>=winsNeeded?teams[0]:wins.right>=winsNeeded?teams[1]:null;
  return winner?{...winner,entry}:proPostseasonTeam(null,entry);
}
function proSeriesGameRow(m,index,{notPlayed=false,notHeld=false}={}){
  if(notHeld)return `<div class="kvl1180-pro-series-game is-unused"><b>${index}차전</b><span>승점 차 4점 이상</span><strong>미개최</strong></div>`;
  if(notPlayed||isNotRequired(m))return `<div class="kvl1180-pro-series-game is-unused"><b>${index}차전</b><span>${esc(nonPlayReason(m))}</span><strong>미실시</strong></div>`;
  if(!m)return `<div class="kvl1180-pro-series-game is-pending"><b>${index}차전</b><span>일정 미정</span><strong>예정</strong></div>`;
  const sc=proSeriesResult(m),label=[shortDate(date(m)),time(m)?time(m)+' KST':''].filter(Boolean).join(' · ');
  if(!sc)return `<div class="kvl1180-pro-series-game is-pending"><b>${index}차전</b><span>${esc(label||'일정 미정')}</span><strong>${['live','in_progress'].includes(String(m.status||'').toLowerCase())?'진행 중':'예정'}</strong></div>`;
  const h=resolveTeam(m.home),a=resolveTeam(m.away);
  return `<div class="kvl1180-pro-series-game is-complete"><b>${index}차전</b><span>${esc(label)}</span><strong>종료</strong><div class="kvl1180-pro-game-result"><span>${esc(name(h))}</span><em>${sc.home}–${sc.away}</em><span>${esc(name(a))}</span></div></div>`;
}
function proSeriesStage({step,title,series,left,right,matches,maxGames,winsNeeded,note,cls,period,notHeld=false}){
  if(!notHeld)[left,right]=proSeriesTeams(left,right,matches);
  const games=new Map(matches.map((m,i)=>[proSeriesOrdinal(m,i+1),m]));
  let clinchedAt=0;
  for(let i=1;!notHeld&&i<=maxGames;i++){
    const partial=proSeriesScore([...games].filter(([n])=>n<=i).map(([,m])=>m),left.code,right.code);
    if(partial.left>=winsNeeded||partial.right>=winsNeeded){clinchedAt=i;break;}
  }
  const scoreLine=proSeriesScore(notHeld?[]:clinchedAt?[...games].filter(([n])=>n<=clinchedAt).map(([,m])=>m):matches,left.code,right.code);
  const started=matches.some(m=>!!proSeriesResult(m)||['live','in_progress'].includes(String(m.status||'').toLowerCase())),paired=!notHeld&&!!left.code&&!!right.code;
  const status=notHeld?'준PO 미개최':clinchedAt?'시리즈 종료':started?'시리즈 진행 중':paired?'경기 시작 전':'대진 확정 전';
  const periodLabel=proPeriodLabel(period);
  const teamRow=(t,wins)=>`<div class="kvl1180-pro-series-team ${wins>=winsNeeded?'is-winner':''}"><div><small>${esc(t.entry)}</small><strong>${t.html}</strong></div><b class="kvl1180-pro-series-wins" aria-label="${esc(t.name)} 시리즈 ${paired?wins+'승':'승수 미정'}">${paired?wins:'—'}</b>${wins>=winsNeeded?`<span class="kvl1180-pro-series-winner">${cls==='is-final'?'우승':'진출'}</span>`:''}</div>`;
  return `<section class="kvl1180-pro-postseason-stage ${cls||''}" aria-label="${esc(title)}">
    <header><span>STEP ${step}</span><strong>${esc(title)}</strong><small>${esc(series)}</small>${periodLabel?`<small data-postseason-period>공식 기간 ${esc(periodLabel)}</small>`:''}</header>
    <div class="kvl1180-pro-series-summary">
      <div class="kvl1180-pro-series-status"><span>${status}</span><span>시리즈 승</span></div>
      ${teamRow(left,scoreLine.left)}${teamRow(right,scoreLine.right)}
    </div>
    <div class="kvl1180-pro-series-games"><h4>경기 일정·결과</h4>${Array.from({length:maxGames},(_,i)=>proSeriesGameRow(games.get(i+1),i+1,{notPlayed:clinchedAt>0&&i+1>clinchedAt,notHeld})).join('')}</div>
    <footer>${esc(note)}</footer>
  </section>`;
}
function renderProPostseason(root,d,c){
  const seed1=proPostseasonSeed(d,1),seed2=proPostseasonSeed(d,2),seed3=proPostseasonSeed(d,3),seed4=proPostseasonSeed(d,4);
  const qpo=proSeriesMatches(d,'qpo'),po=proSeriesMatches(d,'po'),finals=proSeriesMatches(d,'final');
  const gap=proQpoPointsGap(d),qpoNotHeld=gap!==null&&gap>3&&!!seed3.code&&!!seed4.code;
  const poEntry=qpoNotHeld?{...seed3,entry:'정규리그 3위 · 준PO 미개최로 직행'}:proSeriesAdvancer(seed3,seed4,qpo,1,'준PO 승자 / 미개최 시 정규리그 3위');
  const poWinner=proSeriesAdvancer(seed2,poEntry,po,2,'플레이오프 승자');
  root.innerHTML=`<div class="kvl1180-pro-postseason">
    <div class="kvl1180-pro-postseason-guide"><b>포스트시즌 진출 경로</b><span>정규리그 2위는 PO, 1위는 챔피언결정전으로 직행합니다.</span></div>
    <div class="kvl1180-pro-postseason-ladder">
      ${proSeriesStage({step:1,title:c.qpoLabel||'준플레이오프',series:'조건부 · 단판',left:seed3,right:seed4,matches:qpo,maxGames:1,winsNeeded:1,note:qpoNotHeld?`정규리그 3·4위 승점 차 ${gap}점 · 3위가 플레이오프에 직행합니다.`:c.qpoRule||'정규리그 3·4위 승점 차가 3점 이내일 때 실시',cls:'is-qpo',period:c.periods?.qpo,notHeld:qpoNotHeld})}
      <div class="kvl1180-pro-postseason-link" aria-hidden="true"><span>${qpoNotHeld?'3위 직행':'승자 진출'}</span></div>
      ${proSeriesStage({step:2,title:c.poLabel||'플레이오프',series:'3전 2선승',left:seed2,right:poEntry,matches:po,maxGames:3,winsNeeded:2,note:c.poRule||'준PO 미개최 시 정규리그 3위가 플레이오프 직행',cls:'is-po',period:c.periods?.po})}
      <div class="kvl1180-pro-postseason-link" aria-hidden="true"><span>승자 진출</span></div>
      ${proSeriesStage({step:3,title:c.finalLabel||'챔피언결정전',series:'5전 3선승',left:seed1,right:poWinner,matches:finals,maxGames:5,winsNeeded:3,note:c.finalRule||'시리즈 승자가 V-리그 챔피언',cls:'is-final',period:c.periods?.final})}
    </div>
    <p class="kvl1180-pro-postseason-note">${esc(c.note||'정규리그 순위와 포스트시즌 결과가 확정되면 실제 팀명·경기별 결과·시리즈 승수가 자동 갱신됩니다.')}${c.periodSource?.sourceUrl?` <a data-postseason-source href="${esc(c.periodSource.sourceUrl)}" target="_blank" rel="noopener noreferrer">KOVO 운영요강</a>`:''}</p>
  </div>`;
}
function renderBracketTree(root,d,c){
 const matches=new Map((d.matches||[]).map(m=>[mid(m),m])),rounds=d.bracketRounds||[],seeds=new Map();
 const bye=(slot,next)=>{const p=participant(slot.byeTeam);if(!p)return '';return `<article class="kvl1180-match kvl-tree-bye"><div class="kvl1180-match-head"><strong>부전승</strong><span>${esc(next?.label||'다음 라운드')} 진출</span></div><div class="kvl1180-bracket-team">${isRegional(d)?regionMark(p,'kvl1180-bracket-mark'):logo(p)?`<span class="kvl1180-bracket-mark"><img src="${esc(logo(p))}" alt=""></span>`:`<span class="kvl1180-bracket-mark is-school-mark">${esc(schoolMark(name(p)))}</span>`}<span class="kvl1180-bracket-copy"><strong>${teamLink(p)}</strong>${!isRegional(d)?`<small>${esc(p.region||'')}</small>`:''}</span></div><p>경기 없이 다음 라운드 진출</p></article>`;};
 const connectors=n=>{const paths=[];for(let i=0;i<n;i+=2){const a=(i+.5)*1000/n,b=(i+1.5)*1000/n,m=(a+b)/2;paths.push(`<path d="M0 ${a}H14V${b}H0M14 ${m}H28"/>`);}return `<svg class="kvl-tree-links" viewBox="0 0 28 1000" preserveAspectRatio="none" aria-hidden="true">${paths.join('')}</svg>`;};
 root.innerHTML=`<p class="kvl-tree-help">첫 라운드부터 결승까지 이어지는 대진표입니다. 좌우로 움직여 전체 진출 경로를 확인하세요.</p><div class="kvl-tree-scroll" role="region" tabindex="0" aria-label="${esc(c.title||'전체 토너먼트 대진표')}"><div class="kvl-tree-bracket" style="--tree-columns:${rounds.length};--tree-slots:${rounds[0]?.slots.length||1}">${rounds.map((r,i)=>`<section class="kvl-tree-round" data-tree-round="${esc(r.round)}"><h4>${esc(r.label)}</h4><div class="kvl-tree-round-body" style="grid-template-rows:repeat(${r.slots.length},minmax(0,1fr))">${r.slots.map(slot=>{const m=matches.get(slot.matchId);return `<div class="kvl-tree-slot" ${m?`data-tree-match="${esc(mid(m))}"`:`data-tree-bye="${esc(slot.byeTeam)}"`}>${m?bmatch(m,m.bracketLabel||r.label,seeds).replace('</article>',(m.scoreNote?`<p class="kvl-score-note">${esc(m.scoreNote)}</p>`:'')+'</article>'):bye(slot,rounds[i+1])}</div>`;}).join('')}${i<rounds.length-1?connectors(r.slots.length):''}</div></section>`).join('')}</div></div>`;
 renderDomesticRuleCard(d,'knockout',root);
}
function renderKnockout(d){
  const root=q('[data-kvl-component="knockout"]');if(!root)return;const c=cfg(d).knockout;if(c.mode==='none'){root.innerHTML=`<div class="kvl1180-schedule-empty">${esc(c.emptyMessage||'이 대회는 결선 토너먼트를 사용하지 않습니다.')}</div>`;return;}if(c.mode==='bracket-tree'){renderBracketTree(root,d,c);return;}if(c.mode==='pro-postseason'){renderProPostseason(root,d,c);return;}
  const all=d.matches||[],qf=all.filter(m=>round(m)==='QF'),sf=all.filter(m=>round(m)==='SF'),final=all.find(m=>round(m)==='FINAL'),bronze=all.find(m=>round(m)==='BRONZE');if(!qf.length&&!sf.length&&!final){
    const placeholder=(label)=>`<article class="kvl1180-match is-placeholder"><div class="kvl1180-match-head"><strong>${esc(label)}</strong><span>대진 미정</span></div><div class="kvl1180-bracket-team"><span class="kvl1180-bracket-mark is-path">?</span><span class="kvl1180-bracket-copy"><strong>대진 미정</strong><small>공식 대진 발표 전</small></span><b class="kvl1180-team-score">-</b></div><div class="kvl1180-bracket-team"><span class="kvl1180-bracket-mark is-path">?</span><span class="kvl1180-bracket-copy"><strong>대진 미정</strong><small>공식 대진 발표 전</small></span><b class="kvl1180-team-score">-</b></div></article>`;
    if(c.mode==='bracket-4'){
      root.innerHTML=`<div class="kvl1180-bracket"><div class="kvl1180-bracket-ladder is-bracket-4"><section class="kvl1180-round kvl1180-round-sf"><h4 class="kvl1180-round-title">${esc(c.sfLabel||'준결승 · Semifinals')}</h4><div class="kvl1180-round-body">${placeholder('SF1')}${placeholder('SF2')}</div></section><span class="kvl1180-bracket-gap"></span><section class="kvl1180-round kvl1180-round-final"><h4 class="kvl1180-round-title">${esc(c.finalLabel||'결승 · Final')}</h4><div class="kvl1180-round-body">${placeholder('FINAL')}</div></section></div><div class="kvl1180-bronze"><h4 class="kvl1180-bronze-title">${esc(c.bronzeLabel||'3위 결정전 · Bronze Medal Match')}</h4>${placeholder('3RD')}</div></div>`;
    }else{
      root.innerHTML=`<div class="kvl1180-bracket"><div class="kvl1180-bracket-ladder"><section class="kvl1180-round kvl1180-round-qf"><h4 class="kvl1180-round-title">${esc(c.qfLabel||'8강 · Quarterfinals')}</h4><div class="kvl1180-round-body"><div class="kvl1180-qf-pair">${placeholder('QF1')}${placeholder('QF2')}</div><div class="kvl1180-qf-pair">${placeholder('QF3')}${placeholder('QF4')}</div></div></section><span class="kvl1180-bracket-gap"></span><section class="kvl1180-round kvl1180-round-sf"><h4 class="kvl1180-round-title">${esc(c.sfLabel||'준결승 · Semifinals')}</h4><div class="kvl1180-round-body">${placeholder('SF1')}${placeholder('SF2')}</div></section><span class="kvl1180-bracket-gap"></span><section class="kvl1180-round kvl1180-round-final"><h4 class="kvl1180-round-title">${esc(c.finalLabel||'결승 · Final')}</h4><div class="kvl1180-round-body">${placeholder('FINAL')}</div></section></div><div class="kvl1180-bronze"><h4 class="kvl1180-bronze-title">${esc(c.bronzeLabel||'3위 결정전 · Bronze Medal Match')}</h4>${placeholder('3RD')}</div></div>`;
    }
    appendPlacementMatches(root,d,seedMap(d));
    renderDomesticRuleCard(d,'knockout',root);return;
  }
  const seeds=seedMap(d),fourTeam=c.mode==='bracket-4'||(!qf.length&&sf.length>0);
  if(fourTeam){
    root.innerHTML=`<div class="kvl1180-bracket"><div class="kvl1180-bracket-ladder is-bracket-4"><section class="kvl1180-round kvl1180-round-sf"><h4 class="kvl1180-round-title">${esc(c.sfLabel||'준결승 · Semifinals')}</h4><div class="kvl1180-round-body">${sf.map((m,i)=>bmatch(m,m.bracketLabel||`SF${i+1}`,seeds)).join('')}</div></section><span class="kvl1180-bracket-gap"></span><section class="kvl1180-round kvl1180-round-final"><h4 class="kvl1180-round-title">${esc(c.finalLabel||'결승 · Final')}</h4><div class="kvl1180-round-body">${bmatch(final,final?.bracketLabel||'FINAL',seeds)}</div></section></div>${bronze?`<div class="kvl1180-bronze"><h4 class="kvl1180-bronze-title">${esc(c.bronzeLabel||'3위 결정전 · Bronze Medal Match')}</h4>${bmatch(bronze,bronze.bracketLabel||'3RD',seeds)}</div>`:''}</div>`;
    appendPlacementMatches(root,d,seeds);
    renderDomesticRuleCard(d,'knockout',root);return;
  }
  const byNext=new Map();qf.forEach((m,i)=>{const k=m.nextMatchId||m.next_match_id||`SF${Math.floor(i/2)+1}`;if(!byNext.has(k))byNext.set(k,[]);byNext.get(k).push({m,label:m.bracketLabel||`QF${i+1}`});});
  const pairs=sf.map((m,i)=>byNext.get(mid(m))||byNext.get(`SF${i+1}`)||[]),used=new Set(pairs.flat().map(x=>mid(x.m))),left=qf.filter(m=>!used.has(mid(m)));while(pairs.length<Math.max(2,sf.length))pairs.push([]);left.forEach((m,i)=>pairs[i%pairs.length].push({m,label:m.bracketLabel||`QF${qf.indexOf(m)+1}`}));
  const fullQuarterfinalField=qf.length>=4;const direct=sf.map((m,i)=>{if(fullQuarterfinalField)return null;const fromQf=new Set((pairs[i]||[]).map(x=>code(winner(x.m))).filter(Boolean));return [m.home,m.away].find(t=>!fromQf.has(code(t)))||null;});
  root.innerHTML=`<div class="kvl1180-bracket"><div class="kvl1180-bracket-ladder"><section class="kvl1180-round kvl1180-round-qf"><h4 class="kvl1180-round-title">${esc(c.qfLabel||'8강 · Quarterfinals')}</h4><div class="kvl1180-round-body">${pairs.map((p,i)=>`<div class="kvl1180-qf-pair">${p.map(x=>bmatch(x.m,x.label,seeds)).join('')}${bbye(direct[i],seeds,i===0?'가':i===1?'나':String(i+1))}</div>`).join('')}</div></section><span class="kvl1180-bracket-gap"></span><section class="kvl1180-round kvl1180-round-sf"><h4 class="kvl1180-round-title">${esc(c.sfLabel||'준결승 · Semifinals')}</h4><div class="kvl1180-round-body">${sf.map((m,i)=>bmatch(m,m.bracketLabel||`SF${i+1}`,seeds)).join('')}</div></section><span class="kvl1180-bracket-gap"></span><section class="kvl1180-round kvl1180-round-final"><h4 class="kvl1180-round-title">${esc(c.finalLabel||'결승 · Final')}</h4><div class="kvl1180-round-body">${bmatch(final,final?.bracketLabel||'FINAL',seeds)}</div></section></div>${bronze?`<div class="kvl1180-bronze"><h4 class="kvl1180-bronze-title">${esc(c.bronzeLabel||'3위 결정전 · Bronze Medal Match')}</h4>${bmatch(bronze,bronze.bracketLabel||'3RD',seeds)}</div>`:''}</div>`;
  appendPlacementMatches(root,d,seeds);
  renderDomesticRuleCard(d,'knockout',root);
}
function pcard(p){
 const d=data(),domestic=isDomesticLike(d);
 const currentRoster=hasClubRoster(d)?d.rosters?.[p.code]?.players:null;
 const count=Array.isArray(currentRoster)?currentRoster.length:p.count??p.rosterCount,asset=p.logo||p.flag;
 if(domestic){
   const participantCfg=cfg(d).participants,school=p.fullName||p.name||'';
   const href=participantCfg.linkMode==='team-roster'?rosterAction(d,p).href:participantCfg.linkMode==='team-results'?viewUrl('team',{team:p.code}):'university-team.html?school='+encodeURIComponent(school);
   return `<a class="kvl1180-participant-button" data-team-code="${esc(p.code||'')}" href="${esc(href)}" ${hasDomesticRoster(d)?'aria-expanded="false" aria-controls="team-roster"':''}>${isRegional(d)?regionMark(p,'kvl-participant-flag'):asset?`<span class="kvl-participant-flag"><img src="${esc(asset)}" alt="${esc(p.name||'')} 엠블럼" loading="lazy"></span>`:`<span class="kvl-participant-flag is-text-mark" aria-hidden="true"><b>${esc(schoolMark(p.name))}</b></span>`}<span class="kvl1180-participant-button-copy"><strong>${esc(p.name||'미정')}</strong>${p.region&&!isRegional(d)?`<small>${esc(p.region)}</small>`:''}${count!==undefined?`<small>${esc(count)}명</small>`:''}</span>${hasDomesticRoster(d)?'<span class="kvl1180-participant-chevron" aria-hidden="true">⌄</span>':''}</a>`;
 }
 const action=rosterAction(d,p),available=action.available;
 if(available&&action.mode==='full')return `<button type="button" class="kvl1180-participant-button" data-team-code="${esc(p.code||'')}" data-roster-internal="true" aria-pressed="false">${asset?`<span class="kvl-participant-flag"><img src="${esc(asset)}" alt="${esc(p.name||'')} 엠블럼" loading="lazy"></span>`:'<span class="kvl-participant-flag" aria-hidden="true"></span>'}<span class="kvl1180-participant-button-copy"><strong>${esc(p.name||'미정')}</strong><small>${esc(p.en||p.code||'')}${count!==undefined?` · ${esc(count)}명`:''}</small></span></button>`;
 if(action.href)return `<a class="kvl1180-participant-button" data-team-code="${esc(p.code||'')}" href="${esc(action.href)}">${asset?`<span class="kvl-participant-flag"><img src="${esc(asset)}" alt="${esc(p.name||'')} 엠블럼" loading="lazy"></span>`:'<span class="kvl-participant-flag" aria-hidden="true"></span>'}<span class="kvl1180-participant-button-copy"><strong>${esc(p.name||'미정')}</strong><small>${esc(p.en||p.code||'')}${count!==undefined?` · ${esc(count)}명`:''}</small></span></a>`;
 return `<button type="button" class="kvl1180-participant-button" data-team-code="${esc(p.code||'')}" disabled aria-disabled="true" title="등록 선수명단 미제공">${asset?`<span class="kvl-participant-flag"><img src="${esc(asset)}" alt="${esc(p.name||'')} 엠블럼" loading="lazy"></span>`:'<span class="kvl-participant-flag" aria-hidden="true"></span>'}<span class="kvl1180-participant-button-copy"><strong>${esc(p.name||'미정')}</strong><small>${esc(p.en||p.code||'')}${count!==undefined?` · ${esc(count)}명`:''} · 명단 미제공</small></span></button>`;
}
function participantDisplayRows(rows,c,domestic){
  const mode=domestic?'name-ko':String(c.sort||'source');
  if(mode==='name-ko')return rows.slice().sort((a,b)=>String(a.name||'').localeCompare(String(b.name||''),'ko-KR',{numeric:true,sensitivity:'base'}));
  if(mode==='name-en')return rows.slice().sort((a,b)=>String(a.en||a.name||'').localeCompare(String(b.en||b.name||''),'en',{numeric:true,sensitivity:'base'}));
  return rows.slice();
}
function displayGroups(list,c){
  const domestic=isDomesticLike(data());
  if(c.mode==='groups'){
    const map=new Map();list.forEach(p=>{const g=p.group||'참가국';if(!map.has(g))map.set(g,[]);map.get(g).push(p);});
    return [...map.entries()].map(([g,rows])=>[domestic?groupLabel(g):g,participantDisplayRows(rows,c,domestic)]);
  }
  // Flat participation has no official pools. Columns belong to CSS layout, not data grouping.
  // Keep one alphabetical list and one heading; never imply artificial 1–8 / 9–16 pools.
  const ordered=participantDisplayRows(list,c,domestic);
  return [[c.groupLabel||(domestic?'참가팀':'참가국'),ordered]];
}
function renderParticipants(d){const root=q('[data-kvl-component="participants"]');if(!root)return;const roster=q('[data-kvl-component="roster"]');if(roster&&root.contains(roster))root.after(roster);q('#rosters')?.classList.toggle('has-inline-rosters',hasDomesticRoster(d));q('#rosters')?.classList.toggle('has-club-rosters',hasClubRoster(d));const c=cfg(d).participants,list=d.participants||[];if(!list.length){root.innerHTML='<div class="kvl1180-participants-empty">참가국 정보 확인 중입니다.</div>';return;}const groups=displayGroups(list,c),domestic=isDomesticLike(d);root.innerHTML=`<div class="kvl1180-participant-groups">${groups.map(([g,rows])=>`<article class="kvl1180-participant-group"><header class="kvl1180-participant-group-head"><strong>${esc(g)}</strong><span>${rows.length}${domestic?'팀':'개국'}</span></header><div class="kvl1180-participant-buttons">${rows.map(pcard).join('')}</div></article>`).join('')}</div>`;
 if(domestic&&!hasDomesticRoster(d)){root.onclick=null;const roster=q('[data-kvl-component="roster"]');if(roster)roster.innerHTML='';return;}
 root.onclick=e=>{const btn=e.target.closest('[data-team-code]');if(!btn||!root.contains(btn)||btn.disabled||e.ctrlKey||e.metaKey||e.shiftKey||e.altKey)return;const teamCode=btn.dataset.teamCode,t=window.KVLCompetitionDataV2.participant(d,teamCode),action=rosterAction(d,t);if(action.mode==='full'&&action.available){e.preventDefault();if(hasDomesticRoster(d)&&btn.classList.contains('is-active')){const u=new URL(location.href);u.searchParams.delete('team');u.hash='';history.pushState(null,'',u.pathname+u.search);markRosterSelection(root,null);const panel=q('[data-kvl-component=roster]');panel.innerHTML='';positionRoster(d,null);return;}selectRosterTeam(d,teamCode,{push:domestic,scroll:domestic});}};
 const params=new URLSearchParams(location.search),wanted=params.get('team')||d.focusTeamCode,first=list.find(p=>String(p.code)===wanted)||(!domestic&&!params.has('team')?list[0]:null);if(first){markRosterSelection(root,first.code);renderRoster(d,first.code);positionRoster(d,first.code);}else{q('[data-kvl-component="roster"]').innerHTML=`<p class="kvl1180-roster-pending">${domestic?(d.structure?.roster?.selectHint||'팀을 선택하면 참가선수 명단을 확인할 수 있습니다.'):'이 대회의 참가국을 선택해 주세요.'}</p>`;}}

function sortedRosterPlayers(r){
 return r.players.slice().sort((a,b)=>{
  const an=a.number!==undefined&&a.number!==null&&a.number!==''?Number(a.number):Infinity;
  const bn=b.number!==undefined&&b.number!==null&&b.number!==''?Number(b.number):Infinity;
  return (an-bn)||String(a.name||a.en||'').localeCompare(String(b.name||b.en||''),'ko-KR');
 });
}
function rosterProfileName(p){
 // The 2026 men's VNL snapshot predates the international ID namespace.
 const id=data().competitionId==='KVL-COMP-000001'&&/^KVL-P-000(?:2[3-9]\d|3\d{2}|4[0-4]\d|450)$/.test(p.playerId)
  ?p.playerId.replace('KVL-P-','KVL-I-'):p.playerId;
 const profile=/^KVL-[PI]-\d{6}$/.test(id||'')?`player.html?id=${encodeURIComponent(id)}`:'';
 return profile?`<a href="${esc(profile)}" data-player-id="${esc(id)}" aria-label="${esc(p.name)} 선수 프로필">${esc(p.name)} <span aria-hidden="true">↗</span></a>`:esc(p.name||'미확인');
}
function rosterVolleybox(p){
 try{const u=new URL(p.volleybox||p.volleyboxUrl);return u.protocol==='https:'&&(u.hostname==='volleybox.net'||u.hostname.endsWith('.volleybox.net'))?u.href:'';}catch{return '';}
}
function rosterMark(t,domestic){
 if(isRegional(data()))return regionMark(t);
 const asset=domestic?logo(t):t?.flag;
 return asset?`<img src="${esc(asset)}" alt="${esc(name(t))} ${domestic?'엠블럼':'국기'}">`:`<b aria-hidden="true">${esc(schoolMark(name(t)))}</b>`;
}

// Club snapshots share selection, source notes, profile routing and print with other rosters.
function clubRosterNationality(p){
 const iso2={KOR:'kr',IRI:'ir',USA:'us',BRA:'br',CHN:'cn',PAK:'pk',JPN:'jp',CAN:'ca',CUB:'cu',GER:'de',SRI:'lk',THA:'th',CMR:'cm',IDN:'id',UKR:'ua',SRB:'rs'}[p.nationalityCode];
 const image=iso2&&p.nationality?`<img src="https://flagcdn.com/w40/${iso2}.png" width="22" height="15" alt="" aria-hidden="true" referrerpolicy="no-referrer">`:'';
 return `<span class="kvl-club-nationality-label">${image}<span>${esc(p.nationality||'미확인')}</span></span>`;
}
function clubRosterRow(p){
 const vb=rosterVolleybox(p),birth=p.dob||(p.dobStatus?'확인 중':'미확인');
 const link=vb?`<a class="kvl1180-vb-link" href="${esc(vb)}" target="_blank" rel="noopener noreferrer" aria-label="${esc(p.name)} Volleybox 프로필">VB ↗</a>`:'<span aria-label="Volleybox 미확인">—</span>';
 return `<div class="kvl-club-roster-row" role="row" data-roster-player data-player-id="${esc(p.playerId||'')}"><span class="kvl-club-number" role="cell">${esc(p.number??'—')}</span><span class="kvl-club-name" role="cell"><strong>${rosterProfileName(p)}</strong>${p.en?`<small>${esc(p.en)}</small>`:''}</span><span class="kvl-club-position" role="cell">${esc(p.position||'—')}</span><span class="kvl-club-height" role="cell">${p.heightCm>0?esc(p.heightCm)+'cm':'미확인'}</span><span class="kvl-club-birth" role="cell"${p.sourceNote?` title="${esc(p.sourceNote)}"`:''}>${esc(birth)}</span><span class="kvl-club-nationality" role="cell">${clubRosterNationality(p)}</span><span class="kvl-club-links" role="cell"><span class="kvl-club-desktop-link">${link}</span><details class="kvl-club-details"><summary aria-label="${esc(p.name)} 선수 상세정보">상세</summary><dl><div><dt>생년월일</dt><dd>${esc(birth)}</dd></div><div><dt>국적</dt><dd>${clubRosterNationality(p)}</dd></div><div><dt>Volleybox</dt><dd>${link}</dd></div></dl>${p.sourceNote?`<p>${esc(p.sourceNote)}</p>`:''}</details></span><span data-player-action-slot="${esc(p.playerId||'')}" hidden></span></div>`;
}

function renderRoster(d,teamCode){
 const root=q('[data-kvl-component="roster"]');if(!root)return;
 const c=cfg(d).roster,t=(d.participants||[]).find(x=>x.code===teamCode),r=(d.rosters||{})[teamCode];
 if(c.mode==='none'){root.innerHTML='<p class="kvl1180-roster-pending">이 대회는 등록 선수명단을 제공하지 않습니다.</p>';return;}
 if(c.mode==='link-only'){root.innerHTML=`<div class="kvl1180-roster-pending">${esc(t?.name||teamCode)} · ${rosterButton(d,t)}</div>`;return;}
 if(!r?.players?.length){root.innerHTML=`<p class="kvl1180-roster-pending">${esc(d.rosterPendingLabel||'등록 선수명단은 공식 자료 확인 후 연결합니다.')}</p>`;return;}
 const domestic=hasDomesticRoster(d),clubProfile=hasClubRoster(d),players=sortedRosterPlayers(r),missing=domestic?'미확인':'-',clubLabel=clubProfile?'국적':domestic?'소속 · 학년':(d.clubSeasonLabel||'소속팀')+' · 리그';
 if(clubProfile&&window.KVLVLeagueRosterV2?.render(root,d,t,players))return;
 const rows=clubProfile?players.map(clubRosterRow).join(''):players.map(p=>{
  const korean=`<span class="kvl1180-roster-korean" role="cell">${domestic||d.structure?.presentation==='international-home-v2'?rosterProfileName(p):esc(p.name||missing)}</span>`;
  const official=d.structure?.presentation==='international-home-v2'&&/^https:\/\/en\.volleyballworld\.com\/volleyball\/competitions\/volleyball-nations-league\/players\/\d+$/.test(p.officialProfileUrl||'')?p.officialProfileUrl:'';
  const english=`<span class="kvl1180-roster-name" role="cell"><strong>${official?`<a href="${esc(official)}" target="_blank" rel="noopener noreferrer" aria-label="${esc(p.en)} 공식 선수 프로필">${esc(p.en||missing)} ↗</a>`:esc(p.en||missing)}</strong></span>`;
  const club=domestic?`<span class="kvl1180-club-main">${esc(p.affiliation||name(t))}</span>${p.grade?`<span class="kvl1180-club-country">${esc(p.grade)}학년</span>`:''}`:`<span class="kvl1180-club-main">${esc(p.club?.name||'미확인')}</span>${p.club?.country?`<span class="kvl1180-club-country">${p.club.flag?`<img src="${esc(p.club.flag)}" alt="">`:''}<span>${esc(p.club.country)}${p.club.league?' · '+esc(p.club.league):''}</span></span>`:''}`;
  const vb=rosterVolleybox(p);
  return `<div class="kvl1180-roster-row" role="row" data-roster-player data-player-id="${esc(p.playerId||'')}"><span class="kvl1180-roster-no" role="cell">${esc(p.number??missing)}</span>${domestic?korean+english:english+korean}<span class="kvl1180-roster-pos" role="cell">${esc(p.position||missing)}</span><span class="kvl1180-roster-dob" role="cell">${esc(p.dob||missing)}</span><span class="kvl1180-roster-height" role="cell">${p.heightCm>0?esc(p.heightCm)+'cm':'키 확인 불가'}</span><span class="kvl1180-roster-club ${domestic||p.club?.confirmed?'is-confirmed':''}" role="cell" data-season-label="${esc(domestic?'소속':d.clubSeasonLabel||'소속팀')} · ">${club}</span><span class="kvl1180-roster-vb" role="cell">${vb?`<a class="kvl1180-vb-link" href="${esc(vb)}" target="_blank" rel="noopener noreferrer" aria-label="${esc(p.name)} Volleybox 프로필">${domestic?'<span class="kvl1180-vb-full">Volleybox</span><span class="kvl1180-vb-short">VB</span>':'<span>VB</span>'}<b>↗</b></a>`:`<span class="kvl1180-vb-empty" aria-label="Volleybox 미확인">—</span>`}</span><span data-player-action-slot="${esc(p.playerId||'')}" hidden></span></div>`;
 }).join('');
 const unit=domestic?'팀':'국가',teamLabel=domestic?[isRegional(d)?'':t?.region,d.structure?.divisionLabel].filter(Boolean).join(' · '):'SELECTED TEAM · '+teamCode;
 const statusLabel=clubProfile&&r.rosterKind==='season-notice-snapshot'&&/^등록 공시 기준 \d+명$/.test(r.statusLabel||'')?'등록 공시 기준 '+players.length+'명':r.statusLabel||'등록 '+players.length+'명';
 root.innerHTML=`<article class="kvl1180-team-profile${domestic?' is-domestic-snapshot':''}" aria-labelledby="kvl-roster-team"><header class="kvl1180-team-profile-head"><span class="kvl1180-team-profile-flag${isRegional(d)?' is-region':''}">${rosterMark(t,domestic)}</span><div class="kvl1180-team-profile-copy"><p class="label">${esc(teamLabel)}</p><h3 id="kvl-roster-team">${esc(t?profileName(t):teamCode)}</h3>${t?.en?`<p>${esc(t.en)}</p>`:''}</div><div class="kvl1180-team-profile-meta">${t?.group?`<span>${esc(d.structure?.standings?.mode==='single-league'?t.group:groupLabel(t.group))}</span>`:''}<span>${esc(statusLabel)}</span>${domestic?`<a class="kvl-team-roster-link" href="${esc(viewUrl('team',{team:t.code}))}">이 팀 경기결과 보기</a>`:d.clubSeasonLabel?`<span>${esc(d.clubSeasonLabel)} ${players.filter(p=>p.club?.confirmed).length}/${players.length} 공식확인</span>`:''}</div></header><div class="kvl1180-roster-block"><div class="kvl1180-roster-headline"><div><h4>${esc(c.title||'등록 선수명단')}</h4><p>${esc(d.rosterNote||'대회 당시 등록 선수명단')}</p></div><div class="kvl1180-print-actions"><button type="button" data-print="selected">선택 ${unit} 인쇄</button><button type="button" data-print="all">전체 ${Object.keys(d.rosters||{}).length}${domestic?'팀':'개국'} 인쇄</button></div></div><div class="${clubProfile?'kvl-club-roster-table':'kvl1180-roster-table'}" role="table" aria-label="${esc(t?.name)} ${clubProfile?'선수명단':'등록 선수명단'}"><div class="${clubProfile?'kvl-club-roster-head':'kvl1180-roster-table-head'}" role="row">${(clubProfile?['등번호','선수명','POS','키','생년월일','국적','VB']:['등번호',...(domestic?['한글명','영문명']:['영문명','한글명']),'POS','생년월일','키',clubLabel,domestic?'Volleybox':'VB']).map(label=>`<span role="columnheader">${esc(label)}</span>`).join('')}</div>${rows}</div>${d.rosterSourceNote?`<p class="kvl1180-roster-source"><strong>자료 기준</strong> · ${esc(d.rosterSourceNote)}${clubProfile&&r.sourcePage?' · 팸플릿 '+esc(r.sourcePage)+'쪽':''}${domestic&&r.sourceUrl?` <a href="${esc(r.sourceUrl)}" target="_blank" rel="noopener noreferrer">${esc(r.sourceLinkLabel||'대한체육회 공식 명단')} ↗</a>`:''}</p>`:''}</div></article>`;
 qa('[data-print]',root).forEach(button=>button.onclick=()=>printRoster(d,teamCode,button.dataset.print));
}
async function printRoster(d,teamCode,mode){
 const domestic=hasDomesticRoster(d),clubProfile=hasClubRoster(d),missing=domestic?'미확인':'-',teams=participantDisplayRows((d.participants||[]).filter(t=>d.rosters?.[t.code]?.players?.length&&(mode==='all'||t.code===teamCode)),cfg(d).participants,domestic);
 let root=document.getElementById('kvl1180PrintRoot');if(!root){root=document.createElement('div');root.id='kvl1180PrintRoot';document.body.appendChild(root);}
 const sheets=teams.flatMap(t=>{const all=sortedRosterPlayers(d.rosters[t.code]);return Array.from({length:Math.ceil(all.length/14)},(_,page)=>({t,players:all.slice(page*14,(page+1)*14),count:all.length}));});
 root.innerHTML=sheets.map(({t,players,count},i)=>{return `<section class="kvl-print-sheet"><header class="kvl-print-head"><div class="kvl-print-identity">${rosterMark(t,domestic)}<div><p>K-Volley Lab · ${esc(d.officialName||d.displayName)}</p><h1>${esc(profileName(t))} <small>${esc(domestic?[t.region,d.structure?.divisionLabel].filter(Boolean).join(' · '):[t.en,t.code].filter(Boolean).join(' · '))}</small></h1></div></div><div class="kvl-print-meta"><strong>${t.group?esc(d.structure?.standings?.mode==='single-league'?t.group:groupLabel(t.group))+' · ':''}${count}명</strong><span>${esc(clubProfile?(d.structure?.roster?.printLabel||'공식 팸플릿 수록 명단'):domestic?'대회 당시 등록 명단':(d.clubSeasonLabel||'소속팀')+' 포함')}</span></div></header><div class="kvl-print-table"><div class="kvl-print-table-head">${['등번호',...(domestic?['한글명','영문명']:['영문명','한글명']),'POS','생년월일','키',clubProfile?'국적':domestic?'소속 · 학년':(d.clubSeasonLabel||'소속팀')+' · 리그'].map(label=>`<span>${esc(label)}</span>`).join('')}</div>${players.map(p=>`<div class="kvl-print-row"><span>${esc(p.number??missing)}</span><span>${esc((domestic?p.name:p.en)||missing)}</span><span>${esc((domestic?p.en:p.name)||missing)}</span><span>${esc(p.position||missing)}</span><span>${esc(p.dob||(p.dobStatus?'확인 중':missing))}</span><span>${p.heightCm>0?esc(p.heightCm)+'cm':domestic?'키 확인 불가':'-'}</span><span>${clubProfile?clubRosterNationality(p):esc(domestic?[p.affiliation||name(t),p.grade?p.grade+'학년':''].filter(Boolean).join(' · '):[p.club?.name||'미확인',p.club?.country,p.club?.league].filter(Boolean).join(' · '))}</span></div>`).join('')}</div><footer class="kvl-print-foot"><span>${esc(d.rosterPrintNote||'대회 당시 등록 선수명단')}</span><span>${i+1}/${sheets.length}</span></footer></section>`;}).join('');
 await Promise.all([...root.querySelectorAll('img')].map(img=>img.complete?Promise.resolve():new Promise(resolve=>{img.addEventListener('load',resolve,{once:true});img.addEventListener('error',resolve,{once:true});setTimeout(resolve,1500);})));document.body.classList.add('kvl-print-participants-active');window.print();
}
window.addEventListener('afterprint',()=>document.body.classList.remove('kvl-print-participants-active'));
window.addEventListener('beforeprint',()=>{if(document.querySelector('#kvl1180PrintRoot .kvl-print-sheet'))document.body.classList.add('kvl-print-participants-active');});
function renderFocus(d){
 const root=q('[data-kvl-component="focus"]');if(!root)return;
 const f=d.focus;if(!f){root.hidden=true;root.innerHTML='';return;}root.hidden=false;
 const matches=(d.matches||[]).filter(m=>[code(m.home),code(m.away)].includes(f.code)&&score(m)).sort((a,b)=>(date(a)+time(a)).localeCompare(date(b)+time(b))).slice(-3).reverse();
 root.innerHTML=`<div class="kvl1180-lower"><section class="kvl1180-ranking"><div class="kvl1180-ranking-head"><div class="kvl1180-ranking-title"><span class="kvl1180-ranking-flag">${esc(f.flagEmoji||'')}</span><strong>${esc(f.name)} · FIVB World Ranking</strong></div><a href="${esc(f.rankingUrl)}" target="_blank" rel="noopener noreferrer">랭킹 변동 상세보기 →</a></div><div class="kvl1180-ranking-grid">${['대회 시작 전','현재','이번 대회 누적'].map((label,i)=>`<div><span>${label}</span><strong class="is-empty">${esc(f.values?.[i]??'—')}</strong></div>`).join('')}</div></section><section class="kvl1180-results"><div class="kvl1180-results-head"><strong>${esc(f.name)} 최근 경기 결과</strong><a href="${esc(viewUrl('schedule'))}">전체 결과 보기 →</a></div><div class="kvl1180-results-list">${matches.map(m=>{const home=code(m.home)===f.code,s=score(m),a=home?s.home:s.away,b=home?s.away:s.home;return `<div class="kvl1180-result-row"><strong>vs ${esc(name(home?m.away:m.home))}</strong><span>${a} - ${b}</span><em class="${a>b?'win':'loss'}">${a>b?'승':'패'}</em></div>`}).join('')||'<div class="kvl1180-result-row"><strong>완료 경기 없음</strong><span>—</span><em>—</em></div>'}</div></section></div><p class="kvl1180-footnote">${esc(f.note||'')}</p>`;
}

function render(d=data()){applyVisualBaseline(d);applyStructureLabels(d);bindKpis(d);renderQualifications(d);renderCalendar(d);renderSchedule(d);renderStandings(d);renderFinal(d);renderKnockout(d);renderLeagueStage(d);renderParticipants(d);renderTeamResults(d);renderFocus(d);window.KVLCompetitionTemplateV2?.applyView();document.body.dataset.kvlRenderState='ready';if(window.KVLCompetitionTemplateV2?.currentView()==='rosters'&&location.hash==='#team-roster')requestAnimationFrame(()=>q('#team-roster')?.scrollIntoView({block:'start'}));}
if(!window.KVL_COMPETITION_PAGE_V2?.deferRender){if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',()=>render(),{once:true});else render();}
window.addEventListener('popstate',()=>{renderParticipants(data());renderTeamResults(data());});
window.addEventListener('resize',()=>positionRoster(data(),new URLSearchParams(location.search).get('team')));
function refreshLiveMatches(changed=false){
 const d=data();if(d.structure?.presentationCategory!=='pro-league')return;
 if(changed){renderSchedule(d,false);renderStandings(d);renderKnockout(d);}
 const byId=new Map((d.matches||[]).map(m=>[m.id,m]));
 qa('.kvl1180-match-row[data-match-id]').forEach(row=>{
  const m=byId.get(row.dataset.matchId);if(!m)return;
  const template=document.createElement('template');template.innerHTML=matchRow(m);if(row.outerHTML!==template.content.firstElementChild.outerHTML)row.replaceWith(template.content.firstElementChild);
 });
}
window.KVLCompetitionComponentsV2={render,printRoster,refreshLiveMatches};
})();
