'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{isDeepStrictEqual}=require('node:util');
const root=path.resolve(__dirname,'..'),read=p=>fs.readFileSync(path.join(root,p),'utf8'),json=p=>JSON.parse(read(p));
// #189 established the reviewed 252-person snapshot; #286 added its exact
// professional IDs. Later approved KOVO publication changes current membership.
// Keep the original fixed assertions against that actual, immutable release.
const reviewedCommit='41210ae334c100eaa59018c24f010e5f80fd9ba7',historyCache=new Map();
function historical(file){
 if(!historyCache.has(file))historyCache.set(file,execFileSync('git',['show',`${reviewedCommit}:${file}`],{cwd:root,encoding:'utf8',maxBuffer:8*1024*1024}));
 return historyCache.get(file);
}
const historicalJSON=file=>JSON.parse(historical(file));
const configApi=require('../assets/js/kvl-competition-config-v2.js'),modules=require('../assets/js/kvl-competition-modules-v2.js'),dataApi=require('../assets/js/kvl-competition-data-v2.js');
function load(gender,source=json){
 const slug=`v-league-${gender}-2026-27`,base=`data/competitions/${slug}/`,config=source(base+'config.json');
 const data=modules.apply(configApi.assemble(config,source(base+config.data),{slug,canonical:`https://kvolleylab.com/competition-engine.html?competition=${slug}`}),config.modules||[],(config.modules||[]).map(m=>source(base+m.source)));
 assert.deepEqual(dataApi.validate(data,{production:true}),[]);return data;
}
const expected={men:{KAL:19,HDC:18,WRC:20,KBI:19,KEP:15,OKF:17,SFB:23},women:{GSC:17,KEX:15,HHC:18,HPS:20,IBK:18,RSP:16,SOO:17}};
for(const gender of ['men','women']){
 test(gender+': reviewed snapshot season membership, source fields and canonical identity integrity',()=>{
  const d=load(gender,historicalJSON);assert.equal(d.competitionFamily,'pro');assert.equal(d.structure.presentationCategory,'pro-league');assert.equal(d.structure.knockout.mode,'pro-postseason');
  assert.deepEqual(Object.fromEntries(Object.entries(d.rosters).map(([code,r])=>[code,r.players.length])),expected[gender]);
  const pro=historicalJSON('data/master/player_master_pro_vleague_2026_27_v1.json');
  const known=new Map(pro.map(p=>[p.system.player_id,{name:p.identity.name_ko,dob:p.identity.birth_date||null}]));
  assert.equal(known.size,pro.length,'Professional MASTER IDs must be unique');
  for(const t of d.participants){
   const r=d.rosters[t.code];assert.equal(t.rosterCount,r.players.length);assert.equal(r.rosterKind,'season-notice-snapshot');assert(dataApi.rosterTarget(d,t).available);
   assert.equal(new Set(r.players.map(p=>p.number)).size,r.players.length);
   for(const p of r.players){
    assert.equal(p.sourceId,r.sourceId);assert.match(p.registrationSource,/^https:\/\/kovo.co.kr\/news\/official-notices\/\d+$/);
    assert(p.nationalityCode&&p.nationality);assert(p.heightCm>100&&p.heightCm<230);
    if(p.playerId)assert.deepEqual(known.get(p.playerId),{name:p.name,dob:p.dob});
    if(p.dobStatus){assert.equal(p.dob,null);assert(p.sourceNote);assert.equal(known.get(p.playerId)?.dob,null);}
   }
  }
  assert.equal(d.matches.length,126);assert.equal(new Set(d.matches.map(m=>m.id)).size,126);
 });
}
test('reviewed snapshot changes supersede older MASTER and Cup membership',()=>{
 const d=load('men',historicalJSON),kal=d.rosters.KAL.players;
 const lee=kal.find(p=>p.name==='이준');assert.equal(lee.number,13);assert.equal(lee.playerId,'KVL-P-001542');assert(lee.registrationSource.endsWith('/158242'));
 assert(!kal.some(p=>['최원빈','송민근'].includes(p.name)));assert.equal(kal.find(p=>p.name==='김영태').position,'MB');assert(kal.find(p=>p.name==='김영태').lastChangeSource.endsWith('/157686'));
 assert(!d.rosters.SFB.players.some(p=>p.name==='이윤재'));
 const all=[...Object.values(d.rosters),...Object.values(load('women',historicalJSON).rosters)].flatMap(r=>r.players);
 assert.equal(all.filter(p=>p.nationalityCode!=='KOR').length,28);assert.equal(all.filter(p=>p.dobStatus).length,6);assert.equal(all.filter(p=>p.playerId).length,252);assert.equal(new Set(all.map(p=>p.playerId)).size,252);
 const text=JSON.stringify(all);assert(!/drive.google|docs.google|salary|관찰메모|예상 연봉/.test(text));
});

const teams={KAL:'대한항공',HDC:'현대캐피탈',WRC:'우리카드',KBI:'KB손해보험',KEP:'한국전력',OKF:'OK저축은행',SFB:'삼성화재',GSC:'GS칼텍스',KEX:'한국도로공사',HHC:'현대건설',HPS:'흥국생명',IBK:'IBK기업은행',RSP:'정관장',SOO:'SOOP'};
const positionCodes={'세터':'S','아웃사이드히터':'OH','아포짓':'OP','미들블로커':'MB','리베로':'L'};
const normalizeName=value=>String(value||'').replace(/\((?:수련선수|수련|수런선수|외국국적동포\s*선수)\)/g,'').replace(/\s+/g,'').toLowerCase();
const sourceSet=player=>new Set([player.registrationSource,player.lastChangeSource].filter(Boolean));
const currentRows=()=>['men','women'].flatMap(g=>Object.entries(json(`data/competitions/v-league-${g}-2026-27/rosters.json`)).flatMap(([code,team])=>team.players.map(player=>({gender:g==='men'?'남':'여',code,team:teams[code],sourceId:team.sourceId,player}))));
// The reviewed history keeps its original IDs. A current alias is accepted only
// for the exact owner-reviewed professional identity, never by legacy ID alone.
function historicalId(p){
 if(!p.legacyPlayerId)return p.playerId;
 const rows=json('config/quality-audit/player-corrections-v2.json').id_corrections.filter(r=>r.old_id===p.legacyPlayerId&&r.new_id===p.playerId);
 assert.equal(rows.length,1,'Unreviewed identity transition');const r=rows[0];
 assert.equal(p.name,r.name);assert.equal(p.dob||null,r.dob);assert.equal(p.registrationSource,r.registration_source);
 return r.old_id;
}

test('current roster membership and mutable fields match the independent official projection plus reviewed holds',()=>{
 const projection=json('data/kovo/official-notices/2026-27/roster_projection.json');
 const blocked=json('data/kovo/official-notices/2026-27/roster_review_queue.json').blocked_events;
 const rows=currentRows(),used=new Set(),blockedSources=new Set(blocked.map(e=>e.source_url));
 assert.equal(projection.season,'2026-27');assert.ok(projection.active_players.length>0);
 for(const [index,p] of projection.active_players.entries()){
  const possible=rows.map((row,i)=>({...row,index:i})).filter(r=>!used.has(r.index)&&r.gender===p.gender&&r.team===p.team);
  const named=possible.filter(r=>normalizeName(r.player.name)===normalizeName(p.name));
  const matched=named.length===1?named:possible.filter(r=>String(r.player.number)===String(p.number)&&[p.registration_source,p.last_change_source].some(source=>source&&sourceSet(r.player).has(source)));
  assert.equal(matched.length,1,`Projection row ${index} must identify exactly one published player`);
  const row=matched[0],actual=row.player;used.add(row.index);
  assert.equal(String(actual.number),String(p.number),`Projection row ${index} jersey`);
  assert.equal(actual.position,positionCodes[p.position]||p.position,`Projection row ${index} position`);
  assert.equal(actual.registrationSource,p.registration_source,`Projection row ${index} registration source`);
  assert.equal(actual.lastChangeSource,p.last_change_source,`Projection row ${index} change source`);
 }
 const historicalRows=['men','women'].flatMap(g=>Object.values(historicalJSON(`data/competitions/v-league-${g}-2026-27/rosters.json`)).flatMap(t=>t.players));
 for(const [i,row] of rows.entries())if(!used.has(i)){
  const p=row.player;assert.equal(p.recordStatus,'review-hold');
  assert.ok([...sourceSet(p)].some(source=>blockedSources.has(source)),'Unprojected membership needs a blocked official source');
  const prior=historicalRows.find(old=>old.playerId&&old.playerId===historicalId(p));
  assert.ok(prior,'A hold must retain an existing reviewed identity');
  for(const field of ['name','number','position','dob','playerId','registrationSource','lastChangeSource'])assert.equal(field==='playerId'?historicalId(p):p[field],prior[field],`Review hold field ${field}`);
 }
 for(const gender of ['men','women']){
  const d=load(gender),published=json(`data/competitions/v-league-${gender}-2026-27/rosters.json`);
  assert.ok(isDeepStrictEqual(d.rosters,published),'Competition modules must preserve all current published roster fields');
  assert.deepEqual(Object.keys(d.rosters).sort(),Object.keys(expected[gender]).sort());
  for(const team of d.participants)assert.ok(dataApi.rosterTarget(d,team).available);
  assert.equal(d.matches.length,126);assert.equal(new Set(d.matches.map(m=>m.id)).size,126);
 }
});

test('current profiles preserve reviewed identities and leave new official registrations explicitly unlinked',()=>{
 const rows=currentRows(),pro=json('data/master/player_master_pro_vleague_2026_27_v1.json');
 const known=new Map(pro.map(p=>[p.system.player_id,{name:p.identity.name_ko,dob:p.identity.birth_date||null}]));
 assert.equal(known.size,pro.length,'Professional MASTER IDs must be unique');
 const ids=rows.map(r=>r.player.playerId).filter(Boolean);
 assert.equal(new Set(ids).size,ids.length);
 for(const code of Object.keys(teams)){
  const members=rows.filter(r=>r.code===code).map(r=>r.player);
  assert.ok(members.length>0);assert.equal(new Set(members.map(p=>String(p.number))).size,members.length);
 }
 for(const row of rows){
  const p=row.player;assert.equal(p.sourceId,row.sourceId);
  assert.match(p.registrationSource,/^https:\/\/kovo.co.kr\/news\/official-notices\/\d+$/);
  if(p.playerId){
   assert.deepEqual(known.get(p.playerId),{name:p.name,dob:p.dob});
   assert.ok(p.nationalityCode&&p.nationality);assert.ok(p.heightCm>100&&p.heightCm<230);
  }else{
   assert.equal(p.recordStatus,'official-notice-current-unlinked');
   assert.equal(p.profileLinkStatus,'pending-player-id');
   assert.equal(p.profileBasis,'kovo-official-notice-projection');
   for(const field of ['playerId','dob','heightCm','nationality','nationalityCode'])assert.equal(p[field],null,`Unverified profile field ${field} must not be invented`);
  }
  if(p.dobStatus){assert.equal(p.dob,null);assert.ok(p.sourceNote);assert.equal(known.get(p.playerId)?.dob,null);}
 }
 assert.doesNotMatch(JSON.stringify(rows),/drive.google|docs.google|salary|관찰메모|예상 연봉/);
});

test('reviewed baseline membership removals require applied high-confidence official termination evidence',()=>{
 const notices=json('data/kovo/official-notices/2026-27/index.json').notices;
 const events=notices.flatMap(n=>n.events||[]),projection=json('data/kovo/official-notices/2026-27/roster_projection.json');
 const applied=new Set(projection.audit.applied_event_ids);
 const termination=events.find(e=>e.event_id==='158328-01');
 assert.ok(termination);assert.equal(termination.kind,'registration_termination');assert.equal(termination.confidence,'high');
 assert.equal(termination.registered_name,'타루샤');assert.ok(applied.has(termination.event_id));
 const rows=currentRows(),present=new Set(rows.map(r=>historicalId(r.player)).filter(Boolean));
 const baseline=['men','women'].flatMap(g=>Object.values(historicalJSON(`data/competitions/v-league-${g}-2026-27/rosters.json`)).flatMap(t=>t.players));
 const missing=baseline.filter(p=>!present.has(p.playerId));
 for(const player of missing){
  const evidence=events.filter(e=>applied.has(e.event_id)&&e.confidence==='high'&&['registration_termination','contract_termination','release','retirement','voluntary_termination'].includes(e.kind)&&[e.player_name,e.registered_name].some(name=>normalizeName(name)===normalizeName(player.name)));
  assert.ok(evidence.length>0,'A reviewed identity cannot disappear without applied termination evidence');
 }
 assert.ok(missing.some(p=>p.playerId==='KVL-P-001658'));
 assert.equal(present.has('KVL-P-001658'),false);
});

// This is an actual unresolved regression, not an obsolete roster count:
// 157686 reviewed MB was overwritten by the older 155577 projection in 4e708823.
// Keep the current-data failure until the separate notice/data repair is approved.
test('current roster preserves the reviewed 157686 position correction',()=>{
 const p=load('men').rosters.KAL.players.find(p=>p.playerId==='KVL-P-001826');
 assert.equal(historicalId(p),'KVL-P-001629');
 assert.ok(p);assert.equal(p.position,'MB');assert.ok(p.lastChangeSource.endsWith('/157686'));
});

// Never resolve a duplicate ID by silently letting the newest MASTER win.
// This strict check stays in player CI and before player authentication.
test('canonical Player IDs never identify different people across MASTER sources',()=>{
 const known=new Map(),conflicts=[];
 function record(id,name,dob,source){
  if(!id)return;
  const previous=known.get(id),identity={name,dob:dob||null};
  if(previous&&(previous.name!==identity.name||previous.dob!==identity.dob))
   conflicts.push({id,previous,current:{...identity,source}});
  else if(!previous)known.set(id,{...identity,source});
 }
 const national='data/national/player_id_links_v1.json';
 for(const p of json(national).links)record(p.player_id,p.name_ko,p.birth_date,national);
 for(const source of ['data/master/player_master_229_v2.json','data/master/player_master_school_v1.json','data/master/player_master_pro_vleague_2026_27_v1.json']){
  const raw=json(source);
  for(const p of Array.isArray(raw)?raw:raw.players)record(p.system.player_id,p.identity.name_ko,p.identity.birth_date,source);
 }
 assert.ok(isDeepStrictEqual(conflicts,[]),`Global identity conflicts: ${conflicts.length}; a reviewed migration is required, never silent ID reassignment`);
});
