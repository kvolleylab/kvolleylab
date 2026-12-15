(()=>{
const masterSources=[
 {url:'data/master/player_master_229_v2.json',optional:false},
 {url:'data/master/player_master_school_v1.json',optional:true},
 {url:'data/master/player_master_international_v1.json',optional:false},
 {url:'data/master/player_master_pro_vleague_2026_27_v1.json',optional:false},
 {url:'data/domestic/university-u-league-women-2026.json',optional:false,format:'women',competition:'2026 KUSF U-리그',competitionKey:'u-league'},
 {url:'data/domestic/university-danyang-women-2026.json',optional:false,format:'women',competition:'2026 대한항공배 단양대회',competitionKey:'danyang'}
];
const nationalLinksUrl='data/national/player_id_links_v1.json';
const timelineUrl='data/timeline/player_timeline_v1.json',observationUrl='data/observations/player_observations_v1.json',competitionUrl='data/master/competition_master.json';
const participantUrls=['data/competition/vnl-2026-men-participants.json','data/competition/university-league-2026-men-participants.json'];
const area=document.getElementById('playerArea');
const esc=v=>String(v??'').replace(/[&<>'\"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','\"':'&quot;'}[c]));
const val=(v,f='-')=>v===null||v===undefined||v===''?f:String(v);
const shortSchool=name=>String(name||'').replace('국립목포대학교','목포대').replace('경상국립대학교','경상국립대').replace(' 남자배구부','').replace('대학교','대');
const primaryPosition=value=>String(value||'').split(/[\/,+]/).map(x=>x.trim()).filter(Boolean)[0]||'';
function womenCanonical(x,s){return{system:{player_id:x.id||'',display_code:'',status:'active',data_scope:'domestic',competition_level:'university'},identity:{name_ko:x.name||'',name_en:'',gender:'W',nationality:'KOR',birth_date:x.dob||'',birth_year:Number(String(x.dob||'').slice(0,4))||''},physical:{height_cm:x.h||null,weight_kg:null},links:{},source_ids:[`SRC-DOM-UNIV-WOMEN-2026-${s.competitionKey.toUpperCase()}`],current_roster:{team_name:x.s||'',school_name:x.s||'',school_code:'',season:2026,jersey_number:x.n??'',grade:x.g??'',position:x.p||'',draft_eligible:Number(x.g)===4,latest_competition_name:s.competition,latest_competition_start:s.competitionKey==='danyang'?'2026-08-12':'2026'},volleyball:{position:x.p||'',level:'university',grade:x.g??'',draft_eligible:Number(x.g)===4},source_ref:{file:s.url,verification:'공식 팸플릿 Snapshot'},roster_history:[{competition_name:s.competition,competition_start:s.competitionKey==='danyang'?'2026-08-12':'2026',jersey_number:x.n??'',position:x.p||'',height_cm:x.h||null,school_name:x.s||''}]}}
function nationalFallbackCanonical(x){return{system:{player_id:x.player_id||'',display_code:'',status:'national_link_only',data_scope:'domestic',competition_level:'national'},identity:{name_ko:x.name_ko||'',name_en:'',gender:'M',nationality:'KOR',birth_date:x.birth_date||'',birth_year:Number(String(x.birth_date||'').slice(0,4))||''},physical:{height_cm:null,weight_kg:null},links:{},source_ids:['KVL-NATIONAL-PLAYER-ID-LINK'],current_roster:{team_name:'대한민국 대표팀',school_name:'',school_code:'',season:2026,jersey_number:'',grade:'',position:'',draft_eligible:false,latest_competition_name:'대표팀 히스토리 연결'},volleyball:{position:'',level:'national',grade:'',draft_eligible:false,national_team:'대한민국'},source_ref:{file:nationalLinksUrl,verification:'Player ID exact match · 대표팀 DB 연결'}}}
function loadJson(url,optional=false){return fetch(url,{cache:'no-store'}).then(r=>{if(r.ok)return r.json();if(optional&&r.status===404)return[];throw new Error(`${url}: ${r.status}`)}).catch(err=>{if(optional){console.warn(`Optional source skipped: ${url}`,err);return[]}throw err})}
function loadMasterSource(s){return loadJson(s.url,s.optional).then(data=>s.format==='women'?(data.players||[]).map(x=>womenCanonical(x,s)):(Array.isArray(data)?data:(data.players||[])))}
function mergePlayers(groups){const map=new Map();groups.flat().forEach(p=>{const id=p.system?.player_id;if(!id)return;const prev=map.get(id);if(prev&&String(prev.identity?.gender||'').toUpperCase()==='W'&&String(p.identity?.gender||'').toUpperCase()==='W'){p.roster_history=[...(prev.roster_history||[]),...(p.roster_history||[])];p.source_ids=[...new Set([...(prev.source_ids||[]),...(p.source_ids||[])])]}map.set(id,p)});return[...map.values()]}
Promise.all([
 Promise.all(masterSources.map(loadMasterSource)).then(mergePlayers),
 loadJson(nationalLinksUrl,true),
 loadJson(timelineUrl,true),loadJson(observationUrl,true),loadJson(competitionUrl,true),
 Promise.all(participantUrls.map(url=>loadJson(url,true).then(data=>Array.isArray(data)?{participants:data}:data||{participants:[]}))),
 window.KVLVLeagueDraftBridgeV1?.load().catch(e=>{console.warn('Source-verified rookie profiles unavailable',e);return null})||Promise.resolve(null),
 loadJson('data/competitions/v-league-men-2026-27/rosters.json',true),
 loadJson('data/competitions/v-league-women-2026-27/rosters.json',true),
 window.KVLVLeagueDraftBridgeV1?.loadIdentityEvidence().catch(()=>null)||Promise.resolve(null)
]).then(async ([masterPlayers,nationalLinks,timelines,observations,competitions,participantSets,bridge,men,women,identityEvidence])=>{
 const api=window.KVLVLeagueDraftBridgeV1;
 const rookies=bridge&&api?api.activeProfiles(masterPlayers,bridge,men,women,{...identityEvidence,nationalLinks}):[];
 for(const athlete of rookies){
  const at=masterPlayers.findIndex(p=>p.system?.player_id===athlete.system.player_id);
  if(at>=0)masterPlayers[at]=athlete;else masterPlayers.push(athlete);
 }
 const known=new Set(masterPlayers.map(x=>x.system?.player_id).filter(Boolean));
 const fallbackPlayers=(nationalLinks?.links||[]).map(nationalFallbackCanonical).filter(x=>x.system.player_id&&!known.has(x.system.player_id));
 const players=[...masterPlayers,...fallbackPlayers];
 const q=new URLSearchParams(location.search),id=q.get('id'),name=q.get('name'),scope=q.get('scope')||'';
 const conflicting=window.KVLPlayerIdCollisionV1?.isConflict(id)===true;
 const pro=conflicting?masterPlayers.find(x=>x.system?.player_id===(window.KVLPlayerCorrectionsV2?.proId(id)||id)&&x.system?.competition_level==='professional'):null;
 const national=conflicting?(nationalLinks?.links||[]).find(x=>x.player_id===id):null;
 if(conflicting&&pro&&!['pro','national'].includes(scope)){
  area.innerHTML='<section class="pd-card pd-identity-choice"><h1>선수 기록을 구분해 주세요</h1><p>서로 다른 선수에게 같은 과거 식별번호가 연결되어 있습니다. 기록을 자동으로 합치지 않습니다.</p><div class="pd-identity-options"><a href="player.html?id='+encodeURIComponent(id)+'&scope=pro">'+esc(pro.identity.name_ko)+' · 프로 선수 정보</a>'+(national?'<a href="player.html?id='+encodeURIComponent(id)+'&scope=national">'+esc(national.name_ko)+' · 대표팀 기록</a>':'')+'</div></section>';
  window.KVL_PROFILE_CONTEXT={id,level:'ambiguous'};return;
 }
 const p=conflicting?(scope==='pro'?pro:scope==='national'&&national?nationalFallbackCanonical(national):null)
  :players.find(x=>x.system?.player_id===id)||players.find(x=>name&&((x.identity?.name_ko||'').toLowerCase()===name.toLowerCase()||(x.identity?.name_en||'').toLowerCase()===name.toLowerCase()));
 const pid=p?.system?.player_id;
 let profile=p, events=conflicting?[]:snapshotEvents(p,timelines);
 if(/^KVL-I-\d{6}$/.test(pid)){
  const roster=await loadJson('data/competitions/vnl-men-2026/data.json',true);
  const status=verifiedEntry(p,roster);
  profile={...p,volleyball:{...p.volleyball,entry_status:status}};
  events=events.map(event=>({...event,
   note:status?'2026 VNL v25 엔트리 · '+status:'2026 VNL v25 엔트리 미확인',
   team:status?event.team:event.organization
  }));
 }
 let displayBirth='';
 if(p?.system?.competition_level==='professional'&&!p.identity?.birth_date){
  const reviews=await loadJson('data/team-rosters/v-league/kovo-profile-reviews-2026-27.json',true);
  displayBirth=kovoDisplayBirth(p,p.identity?.gender==='M'?men:women,reviews);
 }
 window.KVL_PROFILE_CONTEXT={id:pid||'',level:p?.system?.competition_level||'',scope:conflicting?scope:''};
 render(profile,events,conflicting?[]:observations.filter(o=>o.player_id===pid&&o.visibility==='public'&&o.status!=='deleted'),competitions,participantSets,displayBirth);
}).catch(err=>{console.error(err);area.innerHTML='<div class="pd-empty">선수 데이터를 불러오지 못했습니다.</div>'});
// Display evidence is not an identity key. Never pass this date to account matching.
function kovoDisplayBirth(player,roster,reviews){
 const {system:s,identity:i,current_roster:c}=player;
 if(s?.competition_level!=='professional'||!s.player_id||i?.birth_date||
    !c||c.season!=='2026-27'||reviews?.season!==c.season||!Array.isArray(reviews.players))return '';
 const team=roster?.[c.team_code]?.players;
 if(!Array.isArray(team))return '';
 const rows=team.filter(x=>x?.playerId===s.player_id);
 if(rows.length!==1)return '';
 const row=rows[0];
 if(row.name!==i?.name_ko||row.number!==c.jersey_number||row.position!==c.position||row.dob)return '';
 const matches=reviews.players.filter(x=>x?.team===c.team_code&&x.gender===i.gender&&
  x.name===row.name&&x.number===row.number&&x.position===row.position);
 if(matches.length!==1)return '';
 const review=matches[0];
 if(!/^\d{4}-\d{2}-\d{2}$/.test(review.dob)||!review.profileCode||
    ![row.sourceDob,row.comparisonDob].includes(review.dob))return '';
 if(row.dobStatus==='calendar-unconfirmed'){
  return review.calendarUnspecified===true?review.dob+' (KOVO 표기 · 음력/양력 미표기)':'';
 }
 return row.dobStatus==='source-conflict'&&!review.calendarUnspecified?review.dob+' (KOVO 표기)':'';
}
// A personal profile does not prove registration for this event.
function verifiedEntry(player,data){
 const codes={Japan:'JPN',Poland:'POL',Brazil:'BRA',Belgium:'BEL',Serbia:'SRB',Slovenia:'SLO',
  USA:'USA',Argentina:'ARG','Türkiye':'TUR',Iran:'IRI',Germany:'GER'};
 const rows=data?.rosters?.[codes[player.volleyball?.national_team]]?.players;
 const url=player.links?.fivb_profile;
 if(!Array.isArray(rows)||!url||!player.identity?.birth_date)return '';
 const matches=rows.filter(r=>r?.vnlProfile===url);
 if(matches.length!==1||matches[0].dob!==player.identity.birth_date)return '';
 return ['Active','Reserve'].includes(matches[0].entryStatus)?matches[0].entryStatus:'';
}
// Historical snapshots used KVL-P for both domestic and international players.
function snapshotEvents(player, timelines){
 const system=player?.system;
 if(!system||!Array.isArray(timelines))return [];
 const id=system.player_id;
 const international=/^KVL-I-\d{6}$/.test(id);
 const raw=international?system.legacy_player_id:id;
 if(international && id.replace('KVL-I-','KVL-P-')!==raw)return [];
 const rows=timelines.filter(t=>t.player_id===raw);
 if(rows.length!==1||!Array.isArray(rows[0].events))return [];
 return rows[0].events.filter(e=>{
  if(e.year!==2026||e.event_id!==raw+'-TL-001'||!Array.isArray(e.source_ids)||!e.source_ids.length||
     !e.source_ids.every(s=>player.source_ids?.includes(s)))return false;
  if(international)return e.event_type==='national_team' && e.organization===player.volleyball?.national_team;
  return e.event_type==='education_team' && system.competition_level==='university' &&
    (e.organization===player.current_roster?.school_name ||
     (e.organization==='목포대학교' && player.current_roster?.school_name==='국립목포대학교' &&
      e.source_ids.every(s=>s.includes('-UNIV-2026-MOKPO-'))));
 });
}
function renderTimeline(events){if(!events.length)return'';return[...events].sort((a,b)=>String(b.start_date||b.year||'').localeCompare(String(a.start_date||a.year||''))).map(e=>{const period=e.year===2026 && ['national_team','education_team'].includes(e.event_type)?'2026년 명단 기준':e.end_date?`${val(e.start_date,e.year)} ~ ${e.end_date}`:`${val(e.start_date,e.year)} ~ 현재`;return`<div class="pd-timeline-item"><div class="pd-timeline-year">${esc(period)}</div><div><strong>${esc(e.team||e.organization||e.title||'-')}</strong><div>${esc([e.position,e.note].filter(Boolean).join(' · '))}</div></div></div>`}).join('')}
function renderObservations(notes){if(!notes.length)return'';return[...notes].sort((a,b)=>String(b.observed_at||'').localeCompare(String(a.observed_at||''))).map(n=>`<div class="pd-observation"><div class="pd-observation-head"><strong>${esc(val(n.observed_at,'날짜 미상'))}</strong>${n.competition_id?`<span>${esc(n.competition_id)}</span>`:''}</div>${n.summary?`<p>${esc(n.summary)}</p>`:''}</div>`).join('')}
function renderRosterHistory(p){const rows=Array.isArray(p.roster_history)?p.roster_history:[];if(rows.length<2)return'';return[...rows].sort((a,b)=>String(a.competition_start||a.competition_date||'').localeCompare(String(b.competition_start||b.competition_date||''))).map((r,index,arr)=>{const prev=arr[index-1];const heightChange=prev&&Number(r.height_cm)&&Number(prev.height_cm)?Number(r.height_cm)-Number(prev.height_cm):null;const change=heightChange===null?'':heightChange===0?'변화 없음':`${heightChange>0?'+':''}${heightChange}cm`;return`<div class="pd-history-row"><div><strong>${esc(r.competition_name||r.competition_id||'-')}</strong><small>${esc(r.competition_start||r.competition_date||'')}</small></div><span>${r.jersey_number!==undefined&&r.jersey_number!==''?`#${esc(r.jersey_number)}`:'-'}</span><span>${esc(primaryPosition(r.position_primary||r.position))}</span><span>${r.height_cm?`${esc(r.height_cm)}cm`:'-'}</span><span class="pd-change">${esc(change)}</span><span>${esc(r.school_name||'')}</span></div>`}).join('')}
function renderAchievements(p){const awards=Array.isArray(p.awards)?p.awards:Array.isArray(p.achievements)?p.achievements:[];if(!awards.length)return'';return`<article class="pd-card pd-section"><h2>수상 경력</h2><div class="pd-list">${awards.map(a=>`<div>${esc(typeof a==='string'?a:[a.year,a.competition,a.title||a.award].filter(Boolean).join(' · '))}</div>`).join('')}</div></article>`}
function renderNationalHistory(p){const items=Array.isArray(p.national_team_history)?p.national_team_history:[];if(!items.length)return'';return`<article class="pd-card pd-section"><h2>대표팀 이력</h2><div class="pd-list">${items.map(a=>`<div>${esc(typeof a==='string'?a:[a.year,a.team,a.competition].filter(Boolean).join(' · '))}</div>`).join('')}</div></article>`}
function competitionCard(comp,detail,links){return`<div class="pd-competition"><div><span class="pd-competition-year">${esc(comp.identity?.season||2026)}</span><strong>${esc(comp.identity?.name_ko||'-')}</strong><p>${esc(detail)}</p></div><div class="pd-competition-links">${links.map(([name,url])=>url?`<a href="${esc(url)}">${esc(name)}</a>`:'').join('')}</div></div>`}
function schoolCompetitionCard(p){const r=p.current_roster||{};if(!r.latest_competition_name)return'';const grade=r.grade?`${r.grade}학년 · `:'';const jersey=r.jersey_number!==undefined&&r.jersey_number!==''?`#${r.jersey_number} · `:'';return`<div class="pd-competition"><div><span class="pd-competition-year">${esc(r.latest_competition_start||r.season||2026)}</span><strong>${esc(r.latest_competition_name)}</strong><p>${esc(`${r.school_name||'-'} · ${grade}${jersey}${primaryPosition(r.position)||'등록 선수'}`)}</p></div></div>`}
function renderParticipation(p,competitions,participantSets){const s=p.system||{},v=p.volleyball||{},i=p.identity||{},r=p.current_roster||{};if(s.status==='national_link_only')return'';if(['middle_school','high_school'].includes(s.competition_level||v.level||r.school_level))return schoolCompetitionCard(p);if((s.competition_level||v.level)==='university'&&String(i.gender||'').toUpperCase()==='W'){const comp=r.latest_competition_name||'2026 대학배구 여자부';const key=comp.includes('단양')?'danyang':'u-league';return`<div class="pd-competition"><div><span class="pd-competition-year">2026</span><strong>${esc(comp)}</strong><p>${esc(`${r.school_name||'-'} · ${r.grade?`${r.grade}학년 · `:''}${r.jersey_number!==undefined&&r.jersey_number!==''?`#${r.jersey_number} · `:''}${primaryPosition(r.position)||'등록 선수'}`)}</p></div><div class="pd-competition-links"><a href="university-women-rosters.html?competition=${key}">여자부 명단 보기</a></div></div>`}const cards=[];const vnlParts=participantSets[0]?.participants||[],uniParts=participantSets[1]?.participants||[];const team=v.national_team||i.nationality||'';const vnlPart=vnlParts.find(x=>String(x.country).toLowerCase()===String(team).toLowerCase()||String(x.country).toLowerCase()===String(i.nationality).toLowerCase());const vnlComp=competitions.find(x=>x.system?.competition_id==='KVL-COMP-000001');if(vnlPart&&vnlComp&&(!s.player_id?.startsWith('KVL-I-')||v.entry_status))cards.push(competitionCard(vnlComp,`${vnlPart.country_ko||vnlPart.country} 대표팀 · ${v.entry_status||'Roster'}`,[['대회 보기',vnlComp.routes?.hub_page],['국가 페이지',vnlPart.country_page]]));const code=r.school_code||'',school=r.school_name||String(r.team_name||'').replace(' 남자배구부','');const uniPart=uniParts.find(x=>x.school_code===code||x.school_name===school),uniComp=competitions.find(x=>x.system?.competition_id==='KVL-COMP-000002');if(uniPart&&uniComp){const teamPage=`university-team.html?school=${encodeURIComponent(code||school)}`;cards.push(competitionCard(uniComp,`${uniPart.school_name} · ${r.grade?`${r.grade}학년 · `:''}${r.jersey_number!==undefined&&r.jersey_number!==''?`#${r.jersey_number}`:'등록 선수'}`,[['학교 페이지',teamPage]]))}return cards.join('')}
function section(title,body,cls=''){return body?`<article class="pd-card pd-section ${cls}"><h2>${title}</h2>${body}</article>`:''}
function render(p,timelineEvents,observations,competitions,participantSets,displayBirth=''){if(!p){area.innerHTML='<div class="pd-empty">선수를 찾을 수 없습니다.</div>';return}const s=p.system||{},i=p.identity||{},ph=p.physical||{},v=p.volleyball||{},l=p.links||{},r=p.current_roster||{};const title=i.name_ko||i.name_en||'선수',grade=r.grade??v.grade??'',draft=Boolean(r.draft_eligible??v.draft_eligible??false),school=r.school_name||String(r.team_name||'').replace(' 남자배구부','')||v.national_team||'',schoolCode=r.school_code||'',level=s.competition_level||v.level||r.school_level||'',isUniversity=level==='university',isSchool=['middle_school','high_school'].includes(level),isNationalFallback=s.status==='national_link_only',isWomen=String(i.gender||'').toUpperCase()==='W',teamPage=isUniversity&&!isWomen?`university-team.html?school=${encodeURIComponent(schoolCode||school)}`:'';const rawPosition=r.position||v.position||'',positionParts=String(rawPosition).split(/[\/,+]/).map(x=>x.trim()).filter(Boolean),pos1=positionParts[0]||'',pos2=positionParts[1]||'';document.title=`${title} | K-Volley Lab`;const ext=[['Volleybox',l.volleybox],['FIVB / VNL',l.fivb_profile],['KOVO',l.kovo_profile],['Instagram',l.instagram],['YouTube',l.youtube]].filter(([,u])=>u).map(([n,u])=>`<a href="${esc(u)}" target="_blank" rel="noopener">${n}</a>`).join('');const breadcrumb=isUniversity?`<nav class="pd-breadcrumb"><a href="players.html?type=domestic">선수 검색</a><span>›</span>${teamPage?`<a href="${esc(teamPage)}">${esc(shortSchool(school))}</a>`:`<span>${esc(shortSchool(school))}</span>`}<span>›</span><strong>${esc(title)}</strong></nav>`:`<nav class="pd-breadcrumb"><a href="players.html">선수 검색</a><span>›</span>${isSchool?`<span>${esc(school)}</span><span>›</span>`:''}<strong>${esc(title)}</strong></nav>`;const teamAction=teamPage?`<a class="pd-team-link" href="${esc(teamPage)}">${esc(shortSchool(school))} 팀 페이지</a>`:isWomen?`<a class="pd-team-link" href="university-women-rosters.html?competition=${String(r.latest_competition_name||'').includes('단양')?'danyang':'u-league'}">여자부 명단</a>`:'';const levelLabel=level==='middle_school'?'중학교':level==='high_school'?'고등학교':level==='university'?'대학교':level==='professional'?'프로 V-리그':level==='national'?'대표팀 연결':'';const genderLabel=isWomen?'여자부':'남자부';const history=renderRosterHistory(p);const timeline=renderTimeline(timelineEvents);const notes=renderObservations(observations);const participation=renderParticipation(p,competitions,participantSets);const relatedLinks=ext?section('관련 프로필',`<div class="pd-links">${ext}</div>`):'';const compareAction=isNationalFallback||window.KVL_PROFILE_CONTEXT?.scope||window.KVLPlayerIdCollisionV1?.isConflict(s.player_id)?'':`<button type="button" class="pd-compare" data-compare-id="${esc(s.player_id)}" data-compare-name="${esc(title)}">비교 추가</button>`;const previousAcademic=String(r.previous_school||'').trim();
const schoolHigh=x=>/(?:고|여상|상고|공고|고등학교)$/.test(String(x||'').trim());
const schoolUni=x=>/(?:대학교|대)$/.test(String(x||'').trim())||['UCLA','Ontario Tech Uni'].includes(String(x||'').trim());
const highSchool=r.high_school||(level==='high_school'&&schoolHigh(r.school_name||r.team_name)?r.school_name||r.team_name:'')||(schoolHigh(previousAcademic)?previousAcademic:'');
const university=r.university||(isUniversity?r.school_name||'':'')||(schoolUni(previousAcademic)?previousAcademic:'');
const academicRows=[highSchool?`<div class="pd-info-item"><span>고등학교</span><strong>${esc(highSchool)}</strong></div>`:'',university?`<div class="pd-info-item"><span>대학교</span><strong>${esc(university)}</strong></div>`:''].filter(Boolean).join(''); const fallbackNote=isNationalFallback?`<div class="pd-empty" style="margin-top:14px">Player Master 상세정보는 연결 중입니다. 이름·생년월일·Player ID는 대표팀 DB의 정확 일치 매칭을 사용하며, 아래 국가대표 히스토리는 공식/검증 명단에서 불러옵니다.</div>`:'';area.innerHTML=`${breadcrumb}<section class="pd-hero"><div class="pd-card"><p class="eyebrow">K-Volley Lab Player</p><h1 class="pd-title">${esc(title)}</h1><div class="pd-sub">${esc(val(i.name_en,''))}</div><div class="pd-badges"><span class="pd-badge">${esc(genderLabel)}</span>${levelLabel?`<span class="pd-badge">${esc(levelLabel)}</span>`:''}<span class="pd-badge">${esc(val(pos1))}</span>${pos2?`<span class="pd-badge pd-badge-secondary"><small>보조</small>${esc(pos2)}</span>`:''}<span class="pd-badge">${ph.height_cm?`${esc(ph.height_cm)}cm`:'키 확인 불가'}</span>${grade?`<span class="pd-badge">${esc(grade)}학년</span>`:''}${draft?'<span class="pd-badge">드래프트 대상</span>':''}</div><div class="pd-hero-actions">${teamAction}${compareAction}</div>${fallbackNote}</div><div class="pd-card"><div class="pd-summary"><div class="pd-stat"><span>소속</span><strong>${teamPage?`<a class="pd-school-name" href="${esc(teamPage)}">${esc(val(school))}</a>`:esc(val(school))}</strong></div><div class="pd-stat"><span>학년</span><strong>${grade?`${esc(grade)}학년`:'-'}</strong></div><div class="pd-stat"><span>최근 등번호</span><strong>${r.jersey_number!==undefined&&r.jersey_number!==''?`#${esc(r.jersey_number)}`:'-'}</strong></div><div class="pd-stat"><span>최근 대회</span><strong class="pd-stat-small">${esc(val(r.latest_competition_name,'-'))}</strong></div></div></div></section><section class="pd-grid"><article class="pd-card pd-section"><h2>현재 선수 정보</h2><div class="pd-info"><div class="pd-info-item"><span>생년월일</span><strong>${esc(val(i.birth_date||displayBirth))}</strong></div><div class="pd-info-item pd-position-item"><span>포지션</span><strong>${esc(val(pos1))}</strong>${pos2?`<small class="pd-secondary-position">보조포지션 · ${esc(pos2)}</small>`:''}</div><div class="pd-info-item"><span>신장</span><strong>${ph.height_cm?`${esc(ph.height_cm)}cm`:'키 확인 불가'}</strong></div><div class="pd-info-item"><span>체중</span><strong>${ph.weight_kg?`${esc(ph.weight_kg)}kg`:'-'}</strong></div>${academicRows}</div></article>${relatedLinks}${history?section('대회별 변화',`<div class="pd-history">${history}</div>`,'pd-wide'):''}${renderNationalHistory(p)}${renderAchievements(p)}${timeline?section('Career Timeline',`<div class="pd-timeline">${timeline}</div>`):''}${notes?section('관찰 메모',`<div class="pd-observations">${notes}</div>`):''}${participation?section('대회 참가 이력',`<div class="pd-competitions">${participation}</div>`):''}<article class="pd-card pd-section"><h2>정보 정정</h2><div class="pd-empty">공개 출처와 다른 정보가 있다면 Request 메뉴를 통해 선수명과 수정 근거를 보내주세요.</div></article></section>`;window.KVLCompareTray?.render()}
})();