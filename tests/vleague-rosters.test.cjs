'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const root=path.resolve(__dirname,'..'),read=p=>fs.readFileSync(path.join(root,p),'utf8'),json=p=>JSON.parse(read(p));
const configApi=require('../assets/js/kvl-competition-config-v2.js'),modules=require('../assets/js/kvl-competition-modules-v2.js'),dataApi=require('../assets/js/kvl-competition-data-v2.js');
function load(gender){
 const slug=`v-league-${gender}-2026-27`,base=`data/competitions/${slug}/`,config=json(base+'config.json');
 const data=modules.apply(configApi.assemble(config,json(base+config.data),{slug,canonical:`https://kvolleylab.com/competition-engine.html?competition=${slug}`}),config.modules||[],(config.modules||[]).map(m=>json(base+m.source)));
 assert.deepEqual(dataApi.validate(data,{production:true}),[]);return data;
}
// The participant card uses the live roster length. rosterCount is the opening snapshot.
const opening={KAL:19,HDC:18,WRC:20,KBI:19,KEP:15,OKF:17,SFB:23,GSC:17,KEX:15,HHC:18,HPS:20,IBK:18,RSP:16,SOO:17};
const {clubs}=require('../assets/js/kvl-pro-current-master-v1.js');
const projection=json('data/kovo/official-notices/2026-27/roster_projection.json');
const positions={'미들블로커':'MB','아웃사이드히터':'OH','리베로':'L','세터':'S','아포짓':'OP','아포짓(OP)':'OP'};
for(const gender of ['men','women']){
 test(gender+': season membership, source fields and canonical identity integrity',()=>{
  const d=load(gender);assert.equal(d.competitionFamily,'pro');assert.equal(d.structure.presentationCategory,'pro-league');assert.equal(d.structure.knockout.mode,'pro-postseason');
  const teams=clubs[gender==='men'?'M':'W'];
  const rows=projection.active_players.filter(p=>p.gender===(gender==='men'?'남':'여'));
  assert.deepEqual(Object.keys(d.rosters).sort(),Object.keys(teams).sort());
  assert.deepEqual([...new Set(rows.map(p=>p.team))].sort(),Object.values(teams).sort());
  const pro=json('data/master/player_master_pro_vleague_2026_27_v1.json');
  const known=new Map(pro.map(p=>[p.system.player_id,{name:p.identity.name_ko,dob:p.identity.birth_date||null}]));
  assert.equal(known.size,pro.length,'Professional MASTER IDs must be unique');
  for(const t of d.participants){
   const r=d.rosters[t.code];assert.equal(t.rosterCount,opening[t.code]);assert.equal(r.rosterKind,'season-notice-snapshot');assert(dataApi.rosterTarget(d,t).available);
   const active=rows.filter(p=>p.team===teams[t.code]);
   assert.equal(r.players.length,active.length);
   assert.equal(r.players.length,projection.audit.teams.find(p=>p.team===teams[t.code]).total);
   assert.equal(new Set(r.players.map(p=>p.number)).size,r.players.length);
   for(const p of r.players){
    assert.equal(p.sourceId,r.sourceId);assert.match(p.registrationSource,/^https:\/\/kovo.co.kr\/news\/official-notices\/\d+$/);
    const matches=active.filter(x=>Number(x.number)===p.number);
    assert.equal(matches.length,1);
    const [notice]=matches;
    assert.equal(p.registrationSource,notice.registration_source);
    assert.equal(p.lastChangeSource,notice.last_change_source);
    assert.equal(p.currentProjectionStatus,notice.last_status);
    assert.ok(positions[notice.position]);assert.equal(positions[p.position]||p.position,positions[notice.position]);
    if(!p.playerId){
     assert.equal(p.recordStatus,'official-notice-current-unlinked');
     assert.equal(p.profileLinkStatus,'pending-player-id');
     assert.equal(p.officialRegisteredName||p.name,notice.name);
     for(const field of ['nationalityCode','nationality','heightCm','dob'])assert.equal(p[field],null);
     continue;
    }
    assert(p.nationalityCode&&p.nationality);assert(p.heightCm>100&&p.heightCm<230);
    if(p.playerId)assert.deepEqual(known.get(p.playerId),{name:p.name,dob:p.dob});
    if(p.dobStatus){assert.equal(p.dob,null);assert(p.sourceNote);assert.equal(known.get(p.playerId)?.dob,null);}
   }
  }
  assert.equal(d.matches.length,126);assert.equal(new Set(d.matches.map(m=>m.id)).size,126);
 });
}
test('latest reviewed changes supersede older MASTER and Cup membership',()=>{
 const d=load('men'),kal=d.rosters.KAL.players;
 const lee=kal.find(p=>p.name==='이준');assert.equal(lee.number,13);assert.equal(lee.playerId,'KVL-P-001542');assert(lee.registrationSource.endsWith('/158242'));
 assert(!kal.some(p=>['최원빈','송민근'].includes(p.name)));assert.equal(kal.find(p=>p.name==='김영태').position,'MB');assert(kal.find(p=>p.name==='김영태').lastChangeSource.endsWith('/157686'));
 assert(!d.rosters.SFB.players.some(p=>p.name==='이윤재'));
 const all=[...Object.values(d.rosters),...Object.values(load('women').rosters)].flatMap(r=>r.players);
 assert.equal(all.length,projection.audit.total);
 const linked=all.filter(p=>p.playerId);
 assert.equal(new Set(linked.map(p=>p.playerId)).size,linked.length);
 assert.equal(linked.filter(p=>p.nationalityCode!=='KOR').length,27);
 assert.equal(all.filter(p=>p.dobStatus).length,5);
 // Check the actual export independently of the immutable registration snapshot.
 const exportData=JSON.parse(require('node:child_process').execFileSync(process.execPath,[require.resolve('../scripts/pro_current_master.cjs')]));
 const rows=[...exportData.M,...exportData.W];
 assert.equal(rows.length,all.length);
 assert.equal(new Set(rows.map(r=>r[6])).size,all.length);
 for(const r of rows){
  assert.match(r[6],/^KVL-P-\d{6}$/);
  assert.equal(r[10],'https://kvolleylab.com/player.html?id='+r[6]);
 }
 const choi=all.find(p=>p.playerId==='KVL-P-001608');
 assert.equal(choi.dob,'1988-04-19');assert.equal(choi.sourceDob,choi.dob);
 const text=JSON.stringify(all);assert(!/drive.google|docs.google|salary|관찰메모|예상 연봉/.test(text));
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
 assert.deepEqual(conflicts,[],'Player identity conflicts require a reviewed migration; match publication cannot repair or reassign these IDs');
});

test('full school IDs, VNL cross-references and international timeline owners remain distinct',()=>{
 const {gunzipSync}=require('node:zlib');
 const meta=json('data/master/school_v2/meta.json');
 const school=JSON.parse(gunzipSync(Buffer.from(meta.files.map(read).join(''),'base64')));
 const domestic=new Set(school.map(r=>r[0]));
 assert.equal(domestic.size,meta.count);
 assert.equal(school.find(r=>r[0]==='KVL-P-000230')[1],'강노연');
 const master=json('data/master/player_master_international_v1.json');
 const byLegacy=new Map(master.map(p=>[p.system.legacy_player_id,p]));
 assert.equal(byLegacy.size,221);
 const timeline=json('data/timeline/player_timeline_v1.json');
 const intl=timeline.filter(x=>x.events.some(e=>e.source_ids?.some(s=>s.startsWith('SRC-INT-VNL-'))));
 assert.equal(intl.length,master.length);
 for(const p of master){
  const {player_id:id,legacy_player_id:old}=p.system;
  assert.match(id,/^KVL-I-\d{6}$/);
  assert.equal(id,old.replace('KVL-P-','KVL-I-'));
  assert.ok(!domestic.has(id));
  assert.equal(intl.filter(e=>e.player_id===id).length,1);
 }
 const teams=json('data/competitions/vnl-men-2026/data.json').rosters;
 const linked=Object.values(teams).flatMap(t=>t.players||[]).filter(p=>p.playerId?.startsWith('KVL-P-'));
 assert.equal(linked.length,178);
 for(const p of linked){
  const {identity}=byLegacy.get(p.playerId);
  assert.equal(identity.birth_date,p.dob);
  assert.ok(identity.name_ko===p.name||identity.name_en===p.en);
 }
});
