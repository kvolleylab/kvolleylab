(()=>{
const SOURCES=[
 {url:'data/master/player_master_229_v2.json',optional:false},
 {url:'data/master/player_master_school_v1.json',optional:true},
 {url:'data/master/player_master_international_v1.json',optional:false},
 {url:'data/master/player_master_pro_vleague_2026_27_v1.json',optional:false},
 {url:'data/domestic/university-u-league-women-2026.json',optional:false,format:'women',competition:'2026 KUSF U-리그',competitionKey:'u-league'},
 {url:'data/domestic/university-danyang-women-2026.json',optional:false,format:'women',competition:'2026 대한항공배 단양대회',competitionKey:'danyang'}
];
const NATIONAL_LINKS='data/national/player_id_links_v1.json';
const schoolNames={INHA:'인하대학교',SKKU:'성균관대학교',HONGIK:'홍익대학교',KYUNGHEE:'경희대학교',MYONGJI:'명지대학교',KYUNGIL:'경일대학교',HONAM:'호남대학교',JOONGBU:'중부대학교',HANYANG:'한양대학교',KYONGGI:'경기대학교',CHOSUN:'조선대학교',MOKPO:'국립목포대학교',CHUNGNAM:'충남대학교',GYEONGSANG:'경상국립대학교',WOOSUK:'우석대학교'};
const workspace=!!document.querySelector("[data-player-workspace]")||!!document.querySelector("[data-kvl-profile-catalog]");
let players=[];let schoolSearchMode=false;
const el=id=>document.getElementById(id);const text=(v,f='-')=>v===null||v===undefined||v===''?f:String(v);const esc=v=>String(v).replace(/[&<>'\"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;","'":"&#39;",'\"':'&quot;'}[c]));
const initialQuery=new URLSearchParams(location.search).get('q')||'';if(initialQuery&&!workspace)el('searchInput').value=initialQuery;
function womenCanonical(x,s){return{system:{player_id:x.id||'',display_code:'',status:'active',data_scope:'domestic',competition_level:'university'},identity:{name_ko:x.name||'',name_en:'',gender:'W',nationality:'KOR',birth_date:x.dob||'',birth_year:Number(String(x.dob||'').slice(0,4))||''},physical:{height_cm:x.h||null,weight_kg:null},links:{},source_ids:[`SRC-DOM-UNIV-WOMEN-2026-${s.competitionKey.toUpperCase()}`],current_roster:{team_name:x.s||'',school_name:x.s||'',school_code:'',season:2026,jersey_number:x.n??'',grade:x.g??'',position:x.p||'',draft_eligible:Number(x.g)===4,latest_competition_name:s.competition,latest_competition_start:s.competitionKey==='danyang'?'2026-08-12':'2026'},volleyball:{position:x.p||'',level:'university',grade:x.g??'',draft_eligible:Number(x.g)===4},source_ref:{file:s.url,verification:'공식 팸플릿 Snapshot'}}}
function nationalFallbackCanonical(x){return{system:{player_id:x.player_id||'',display_code:'',status:'national_link_only',data_scope:'domestic',competition_level:'national'},identity:{name_ko:x.name_ko||'',name_en:'',gender:'M',nationality:'KOR',birth_date:x.birth_date||'',birth_year:Number(String(x.birth_date||'').slice(0,4))||''},physical:{height_cm:null,weight_kg:null},links:{},source_ids:['KVL-NATIONAL-PLAYER-ID-LINK'],current_roster:{team_name:'대한민국 대표팀',school_name:'',school_code:'',season:2026,jersey_number:'',grade:'',position:'',draft_eligible:false,latest_competition_name:'대표팀 히스토리 연결'},volleyball:{position:'',level:'national',grade:'',draft_eligible:false,national_team:'대한민국'},source_ref:{file:NATIONAL_LINKS,verification:'Player ID exact match · 대표팀 DB 연결'}}}
function loadSource(s){return fetch(s.url,{cache:'no-store'}).then(r=>{if(r.ok)return r.json();if(s.optional&&r.status===404)return[];throw new Error(`${s.url}: ${r.status}`)}).then(data=>{if(s.format==='women')return(data.players||[]).map(x=>womenCanonical(x,s));return Array.isArray(data)?data:(data.players||[])}).catch(err=>{if(s.optional){console.warn(`Optional player source skipped: ${s.url}`,err);return[]}throw err})}
function loadNationalLinks(){return fetch(NATIONAL_LINKS,{cache:'no-store'}).then(r=>r.ok?r.json():{links:[]}).catch(err=>{console.warn('National player link source skipped',err);return{links:[]}})}
function schoolCode(p){return p.current_roster?.school_code||(()=>{const src=(p.source_ids||[]).find(id=>id.includes('UNIV-2026-'))||'';const m=src.match(/UNIV-2026-([A-Z]+)-/);return m?m[1]:''})()}
function levelOf(p){const level=p.system?.competition_level||p.volleyball?.level||p.current_roster?.school_level||'';if(['middle_school','high_school','university','professional','national'].includes(level))return level;return p.identity?.nationality&&p.identity.nationality!=='KOR'?'international':'domestic'}
function primaryPosition(value){return String(value||'').split(/[\/,+]/).map(x=>x.trim()).filter(Boolean)[0]||''}
function normalizeGender(value){const v=String(value||'').toUpperCase();return ['W','F','FEMALE','여','여자'].includes(v)?'W':'M'}
function normalize(p){const sys=p.system||{},id=p.identity||{},phy=p.physical||{},vol=p.volleyball||{},roster=p.current_roster||{};const sc=schoolCode(p);const level=levelOf(p);const intl=level==='international';const school=roster.school_name||(level==='professional'?roster.team_name:'')||schoolNames[sc]||'';const grade=roster.grade??vol.grade??'';const draft=Boolean(roster.draft_eligible??vol.draft_eligible??false);const rawPosition=roster.position||vol.position||'';const position=primaryPosition(rawPosition);const gender=normalizeGender(id.gender);const label=level==='middle_school'?'중학':level==='high_school'?'고교':level==='university'?'대학':level==='professional'?'프로':level==='national'?'대표팀':intl?'국제':'국내';const schoolKey=level==='professional'&&roster.team_name?`team:${roster.team_name}`:sc?`code:${sc}`:school?`name:${school}`:'';const season=String(roster.season??vol.season??'');const sourceFile=String(p.source_ref?.file||'');const currentPro=level==='professional'&&season==='2026-27'&&sourceFile.includes('v-league-');return{playerId:sys.player_id||'',displayCode:sys.display_code||'',nameKo:id.name_ko||'',nameEn:id.name_en||'',birthDate:id.birth_date||'',nationality:id.nationality||'',height:phy.height_cm||'',position,rawPosition,team:vol.national_team||roster.team_name||'',clubTeam:level==='professional'?(roster.team_name||vol.team_name||''):'',schoolCode:sc,school,schoolKey,grade,gradeLabel:grade?`${grade}학년`:'',draftEligible:draft,type:intl?'international':'domestic',level,label,gender,jersey:roster.jersey_number,season,currentPro,limited:sys.status==='national_link_only',volleybox:p.links?.volleybox||'',highSchool:roster.high_school||(level==='high_school'?roster.school_name||roster.team_name||'':''),university:roster.university||(level==='university'?roster.school_name||roster.team_name||'':''),league:vol.league||'',latestCompetition:roster.latest_competition_name||'',publicLinks:{fivb_profile:p.links?.fivb_profile||'',kovo_profile:p.links?.kovo_profile||''},nationalHistory:Array.isArray(p.national_team_history)?p.national_team_history:[],awards:Array.isArray(p.awards)?p.awards:Array.isArray(p.achievements)?p.achievements:[],sourceIds:p.source_ids||[],sourceRef:p.source_ref||{},rosterHistory:p.roster_history||[]}}
function uniqueById(list){const map=new Map();list.forEach(p=>{if(p.playerId)map.set(p.playerId,p)});return[...map.values()]}
function fillFilters(){const schools=[...new Map(players.filter(p=>p.schoolKey&&p.school).map(p=>[p.schoolKey,p.school])).entries()].sort((a,b)=>a[1].localeCompare(b[1],'ko'));const positions=[...new Set(players.map(p=>p.position).filter(Boolean))].sort();schools.forEach(([key,label])=>el('schoolFilter').insertAdjacentHTML('beforeend',`<option value="${esc(key)}">${esc(label)}</option>`));positions.forEach(v=>el('positionFilter').insertAdjacentHTML('beforeend',`<option value="${esc(v)}">${esc(v)}</option>`))}
function profileRoute(p){const u='player.html?id='+encodeURIComponent(p.playerId);return window.KVLPlayerIdCollisionV1?.isConflict(p.playerId)?u+(p.level==='professional'?'&scope=pro':'&scope=national'):u;}
function render(list){el('resultCount').textContent=`검색 결과 ${list.length}명`;if(!list.length){el('playerGrid').innerHTML='<div class="ps-empty">검색 결과가 없습니다.</div>';return}el('playerGrid').innerHTML=list.map(p=>{const showBigNumber=schoolSearchMode&&p.type==='domestic'&&p.level!=='university'&&p.level!=='national'&&p.jersey!==undefined&&p.jersey!==null&&p.jersey!=='';const title=showBigNumber?`<span class="ps-jersey-title">#${esc(p.jersey)}</span> ${esc(p.nameKo||p.nameEn||'선수')}`:esc(p.nameKo||p.nameEn||'선수');const compare=p.limited||window.KVLPlayerIdCollisionV1?.isConflict(p.playerId)?'':`<button type="button" data-compare-id="${esc(p.playerId)}" data-compare-name="${esc(p.nameKo||p.nameEn||'선수')}">비교 추가</button>`;return`<article class="ps-card ps-${p.gender==='W'?'women':'men'}${showBigNumber?' ps-school-result':''}"><a class="ps-card-link" href="${profileRoute(p)}"><div class="ps-card-top"><div class="ps-namebox"><h2>${title}</h2><div class="ps-en">${esc(p.nameEn||'')}</div></div><div class="ps-badges"><span class="ps-gender">${p.gender==='W'?'여자부':'남자부'}</span><span class="ps-type">${p.label}</span></div></div>${p.draftEligible?'<div class="ps-draft">드래프트 대상</div>':'<div class="ps-draft-slot"></div>'}<div class="ps-meta"><span class="ps-school">소속 <b>${esc(text(p.team||p.school))}</b></span><span>학년 <b>${esc(p.gradeLabel||'-')}</b></span><span>포지션 <b>${esc(text(p.position))}</b></span><span>키 <b>${p.height?`${esc(p.height)}cm`:'-'}</b></span><span class="ps-birth">생년월일 <b>${esc(text(p.birthDate))}</b></span><span>등번호 <b>${p.jersey!==undefined&&p.jersey!==null&&p.jersey!==''?`#${esc(p.jersey)}`:'-'}</b>${showBigNumber?'<small class="ps-recent-note">최근 대회 기준</small>':''}</span></div></a><div class="ps-card-actions">${compare}<a href="${profileRoute(p)}">상세보기</a></div></article>`}).join('');window.KVLCompareTray?.render()}
function apply(){const q=el('searchInput').value.trim().toLowerCase();const type=el('typeFilter').value;const level=el('levelFilter').value;const gender=el('genderFilter').value;const school=el('schoolFilter').value;const grade=el('gradeFilter').value;const position=el('positionFilter').value;const draft=el('draftFilter').value;let list=players.filter(p=>{const hay=[p.nameKo,p.nameEn,p.playerId,p.displayCode,p.birthDate,p.nationality,p.team,p.school,p.schoolCode,p.position,p.gradeLabel,p.label].join(' ').toLowerCase();return(!q||hay.includes(q))&&(type==='All'||p.type===type)&&(level==='All'||p.level===level)&&(gender==='All'||p.gender===gender)&&(school==='All'||p.schoolKey===school)&&(grade==='All'||String(p.grade)===grade)&&(position==='All'||p.position===position)&&(draft==='All'||p.draftEligible)});const selectedSchoolMode=school!=='All'&&list.some(p=>p.schoolKey===school&&p.type==='domestic'&&p.level!=='university'&&p.level!=='national');const typedSchoolMode=Boolean(q&&list.length&&list.some(p=>p.school.toLowerCase().includes(q))&&!list.some(p=>(p.nameKo||'').toLowerCase()===q||(p.nameEn||'').toLowerCase()===q));schoolSearchMode=selectedSchoolMode||typedSchoolMode;if(schoolSearchMode)list=[...list].sort((a,b)=>(Number(a.jersey)||999)-(Number(b.jersey)||999)||(a.nameKo||'').localeCompare(b.nameKo||'','ko'));render(list)}
/* Reuse the already reviewed, season-specific Team Finder overlay only for
 * missing identity facts on the same registered player. No MASTER writes. */
async function applyCommonReviewedFacts(catalog,men,women,bridge){
 const api=window.KVLVLeagueProfileEnrichmentV1;
 if(!workspace||!window.KVLCommonPlayerProfileV1||!api?.load)return catalog;
 try{
  const registry=await api.load(),byId=new Map();
  for(const [gender,rosters] of [['M',men],['W',women]]){
   const d=api.apply({competitionId:'KVL-COMP-VLEAGUE-'+gender+'-2026-27',rosters},registry);
   for(const t of Object.values(d.rosters||{}))for(const row of t.players||[]){
    if(!row.playerId)continue;
    const entries=byId.get(row.playerId)||[];entries.push({gender,row});byId.set(row.playerId,entries);
   }
  }
  return catalog.map(p=>{
   const matches=byId.get(p.playerId)||[];
   if(p.level!=='professional'||matches.length!==1||window.KVLPlayerIdCollisionV1?.isConflict(p.playerId)||window.KVLCommonProfileBlockedIds?.has(p.playerId))return p;
   const {gender,row}=matches[0];
   if(p.gender!==gender||p.nameKo!==row.name||(p.birthDate&&row.dob&&p.birthDate!==row.dob))return p;
   const exactDob=!!p.birthDate&&p.birthDate===row.dob;
   const reviewedDob=row.kvlProfileEvidence?.dob?.some(e=>e.kind==='official_club_profile'&&e.identity_match==='team+number+name');
   const registered=(bridge?.registered||[]).filter(r=>r.player_id===p.playerId&&r.gender===gender&&r.name===p.nameKo&&r.registration_source_url===row.registrationSource&&r.number===row.number);
   const rookie=registered.length===1?registered[0]:null;
   const verified=exactDob||reviewedDob||!!rookie;
   if(!verified)return p;
   const q={...p,commonProfileEvidence:row.kvlProfileEvidence||{}};
   if(!q.birthDate&&reviewedDob)q.birthDate=row.dob;
   if(!q.highSchool&&row.kvlHighSchool)q.highSchool=row.kvlHighSchool;
   if(!q.university&&row.kvlUniversity)q.university=row.kvlUniversity;
   if(!q.highSchool&&rookie?.education?.high_school)q.highSchool=rookie.education.high_school;
   if(!q.university&&rookie?.education?.university)q.university=rookie.education.university;
   if(rookie)q.careerDraft={season:'2026-27',kind:rookie.draft_kind,round:rookie.draft_round,pick:rookie.draft_pick,team:rookie.team,source:rookie.draft_source_url};
   else if(row.kvlCareerDraft)q.careerDraft=row.kvlCareerDraft;
   if(!q.height&&row.heightCm>0)q.height=row.heightCm;
   if(!q.nationality&&row.nationalityCode)q.nationality=row.nationalityCode;
   return q;
  });
 }catch(err){console.warn('[KVL common profile: reviewed metadata unavailable]',err);return catalog;}
}
const teamCatalog=!!document.querySelector('[data-kvl-profile-catalog]');
function loadCatalog(){return Promise.all([Promise.all(SOURCES.map(loadSource)),loadNationalLinks(),(teamCatalog?window.KVLVLeagueDraftBridgeV1?.loadForTeamFinder().then(x=>x.bridge):window.KVLVLeagueDraftBridgeV1?.load())?.catch(()=>null)||Promise.resolve(null),...['men','women'].map(g=>fetch('data/competitions/v-league-'+g+'-2026-27/rosters.json',{cache:'no-store'}).then(r=>r.ok?r.json():{}).catch(()=>({})))]).then(async ([groups,nationalData,bridge,men,women])=>{const nationalLinks=nationalData?.links||[];const canonicalById=new Map(nationalLinks.map(x=>[x.player_id,x]));const orig=groups.flat();const api=window.KVLVLeagueDraftBridgeV1;const active=api&&bridge?api.activeProfiles(orig,bridge,men,women):[];const replacements=new Map(active.map(x=>[x.system.player_id,x]));const raw=orig.map(p=>replacements.get(p.system?.player_id)||p);const existing=new Set(raw.map(p=>p.system?.player_id));for(const p of active)if(!existing.has(p.system.player_id))raw.push(p);const projection=window.KVLProCurrentMasterV1?.build(raw,men,women,nationalLinks,active,bridge);const current=projection?.players||raw;const normalized=current.map(normalize);
if(teamCatalog&&projection)for(const [old,id] of projection.aliases){
 const player=normalized.find(p=>p.playerId===id&&p.level==='professional');
 if(player)player.legacyProId=old;
}
if(window.KVLCommonPlayerProfileV1)window.KVLCommonProfileBlockedIds=window.KVLCommonPlayerProfileV1.conflictingIds([...orig.map(normalize),...normalized,...(projection?.canonicalLinks||nationalLinks).map(nationalFallbackCanonical).map(normalize)]);const master=uniqueById(normalized).map(p=>{const exact=p.level==='professional'?null:canonicalById.get(p.playerId);return exact?{...p,nameKo:exact.name_ko||p.nameKo,birthDate:exact.birth_date||p.birthDate}:p});const known=new Set(master.map(p=>p.playerId));const nationalFallback=nationalLinks.map(nationalFallbackCanonical).map(normalize).filter(p=>p.playerId&&!known.has(p.playerId));players=await applyCommonReviewedFacts([...master,...nationalFallback],men,women,bridge);if(workspace)return players;fillFilters();const middle=players.filter(p=>p.level==='middle_school').length;const high=players.filter(p=>p.level==='high_school').length;const university=players.filter(p=>p.level==='university').length;const womenUni=players.filter(p=>p.level==='university'&&p.gender==='W').length;const intl=players.filter(p=>p.type==='international').length;const nationalOnly=players.filter(p=>p.limited).length;el('stats').textContent=`등록 선수 ${players.length}명 · 중학 ${middle}명 · 고교 ${high}명 · 대학 ${university}명(여자 ${womenUni}명) · 국제 ${intl}명${nationalOnly?` · 대표팀 연결 ${nationalOnly}명`:''}`;apply()}).catch(err=>{console.error(err);if(workspace)throw err;el('stats').textContent='선수 데이터를 불러오지 못했습니다.';el('playerGrid').innerHTML='<div class="ps-empty">Player Master 로딩 오류</div>'});}
if(teamCatalog){
 // Load only when a profile actually needs the catalog. Do not race the
 // Team Finder's two-attempt metadata loader when opening a team roster.
 let pending=null;
 Object.defineProperty(window,'KVLPlayerCatalogReady',{configurable:true,get(){
  if(!pending)pending=loadCatalog().catch(err=>{pending=null;throw err});
  return pending;
 }});
}else window.KVLPlayerCatalogReady=loadCatalog();

if(!workspace){['searchInput','typeFilter','levelFilter','genderFilter','schoolFilter','gradeFilter','positionFilter','draftFilter'].forEach(id=>el(id).addEventListener(id==='searchInput'?'input':'change',apply));el('clearFilters').addEventListener('click',()=>{el('searchInput').value='';['typeFilter','levelFilter','genderFilter','schoolFilter','gradeFilter','positionFilter','draftFilter'].forEach(id=>el(id).value='All');apply()});
}
})();