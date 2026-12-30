const test = require('node:test');
const assert = require('node:assert/strict');
const {build} = require('../assets/js/kvl-pro-current-master-v1.js');
const url = 'https://kovo.co.kr/news/official-notices/';
const p = {system:{player_id:'KVL-P-001540',competition_level:'professional'},
  identity:{name_ko:'김명관',birth_date:'1997-07-08',gender:'M'},
  current_roster:{team_code:'HDC',position:'S',jersey_number:6,season:'2026-27'},
  roster_history:[{position:'S'}]};
const q = {name:'김명관',playerId:p.system.player_id,number:6,position:'아포짓(OP)',
  dob:p.identity.birth_date,recordStatus:'reviewed-notice-snapshot',currentProjectionStatus:'position_change',
  registrationSource:url+'155578',lastChangeSource:url+'158644'};
const run = (row={},extra=[],source=[p]) => build(source,{HDC:{players:[{...q,...row},...extra]}},{},[{}]);
test('current position, source and historical record stay distinct',()=>{
  const next = run().players[0];
  assert.equal(next.current_roster.position,'OP');
  assert.equal(next.volleyball.position,'OP');
  assert.equal(next.current_roster.last_change_source,q.lastChangeSource);
  assert.equal(next.roster_history[0].position,'S');
  assert.equal(p.current_roster.position,'S');
  assert.deepEqual(run({},[],[next]).players[0],next);
});
test('number and transfer require corresponding evidence',()=>{
  const change = {position:'S',number:7,currentProjectionStatus:'number_change'};
  assert.equal(run(change).players[0].current_roster.jersey_number,7);
  const transfer = build([p],{KEP:{players:[{...q,...change,currentProjectionStatus:'transfer'}]}},{},[{}]);
  assert.equal(transfer.players[0].current_roster.team_name,'한국전력');
  assert.equal(run({number:7}).players[0],p);
});
test('quarantine, duplicate, identity, unsupported change and source guards',()=>{
  for (const patch of [{playerId:''},{recordStatus:'review-hold'},{dob:''},{dob:'1997-07-09'},
    {name:'동명이인'},{lastChangeSource:'https://example.com/'},{currentProjectionStatus:'registration'}]) {
    assert.ok(run(patch).rows[0].reason);
    assert.equal(run(patch).players[0],p);
  }
  assert.equal(run({},[{...q,number:7}]).players[0],p);
  assert.equal(run({},[{...q,playerId:''}]).players[0],p);
  const id = 'KVL-P-001620';
  assert.ok(run({playerId:id},[],[{...p,system:{...p.system,player_id:id}}]).rows[0].reason);
  assert.equal(run({},[],[{...p,identity:{...p.identity,gender:'W'}}]).rows[0].playerId,undefined);
  assert.equal(build([p],{},{},[]).players[0],p);
});
test('export has no duplicate IDs or links for unresolved rows',()=>{
  const json = require('node:child_process').execFileSync(process.execPath,[require.resolve('../scripts/pro_current_master.cjs')]);
  const groups = JSON.parse(json);
  const seen = new Set();
  for (const rows of [groups.M,groups.W]) {
    assert.equal(new Set(rows.map(row=>row[1])).size,7);
    assert.ok(rows.some(row=>row[6]));
    for (const row of rows) {
      assert.equal(row.length,11);
      if (row[7] === '프로 전용 · 통합 ID 보류') {
        assert.equal(row[6],'');
        const guard = require('../assets/js/player-id-collision-quarantine-v1.js');
        const id = new URL(row[10]).searchParams.get('id');
        assert.ok(guard.isConflict(id));
        assert.equal(row[10],'https://kvolleylab.com/'+guard.profileUrl(id,'pro'));
      } else if (!row[6]) assert.equal(row[10],'');
      else {
        assert.ok(!seen.has(row[6]));
        seen.add(row[6]);
        assert.equal(row[10],'https://kvolleylab.com/player.html?id='+row[6]);
      }
    }
  }
});

const source = ['229_v2','school_v1','international_v1','pro_vleague_2026_27_v1']
  .flatMap(key => require('../data/master/player_master_'+key+'.json'));
const {links} = require('../data/national/player_id_links_v1.json');
const bridge = require('../data/kovo/official-notices/2026-27/draft_registration_bridge.json');
const api = require('../assets/js/kvl-vleague-draft-bridge-v1.js');
const [men,women] = ['men','women'].map(g=>require('../data/competitions/v-league-'+g+'-2026-27/rosters.json'));
function evaluate(m=men,w=women,registry=links,master=source) {
  const active = api.activeProfiles(master,bridge,m,w);
  const raw = master.filter(p=>!active.some(r=>r.system.player_id===p.system.player_id)).concat(active);
  return build(raw,m,w,registry,active,bridge);
}
test('reviewed birth dates require exact club, number and original registration',()=>{
  const result=evaluate();
  for(const [name,dob] of Object.entries({'하승우':'1995-06-02','정호영':'2001-08-23','표승주':'1992-08-07',
    '박상우':'2003-08-08','김채원':'1997-08-15','최민호':'1988-04-19','배하준':'2001-07-31'})) {
    const row=result.rows.find(r=>r.q.name===name);
    if(!row || row.q.registrationSource!==row.registration) continue;
    const p=result.players.find(x=>x.system.player_id===row.id);
    if(row.playerId||row.profilePath) assert.equal(p.identity.birth_date,dob);
  }
  const player=source.find(x=>x.system.player_id==='KVL-P-001671');
  assert.equal(player.identity.birth_date,'');
  const m=structuredClone(men);
  const ha=m.KEP.players.find(x=>x.name==='하승우');
  if (ha) {
    ha.registrationSource=url+'000000';
    assert.ok(evaluate(m).rows.find(r=>r.q===ha).reason);
  }
});
test('school promotion retains the original row and fails closed on conflicting evidence',()=>{
  const result=evaluate();
  for(const [id,name,club] of [['KVL-P-000009','여광우','KEP'],['KVL-P-000033','백창진','OKF']]) {
    const old=source.find(x=>x.system.player_id===id);
    const row=result.rows.find(r=>r.q.name===name&&r.code===club);
    if(!row || row.source!==row.registration) continue;
    assert.equal(row.playerId,id);
    const p=result.players.find(x=>x.system.player_id===id);
    assert.equal(p.identity.name_ko,name);
    assert.equal(p.current_roster.team_code,club);
    assert.deepEqual(p.roster_history.at(-1),old.current_roster);
    const changed=structuredClone(source);
    changed.find(x=>x.system.player_id===id).identity.birth_date='1990-01-01';
    assert.ok(!evaluate(men,women,links,changed).rows.find(r=>r.q===row.q).playerId);
  }
});
test('isolated professional links never grant a global ID or accept an unrelated notice',()=>{
  const current=evaluate();
  for(const row of current.rows.filter(x=>x.profilePath?.includes('scope=pro'))) {
    assert.equal(row.playerId,undefined);
    assert.equal(current.players.find(x=>x.system.player_id===row.id).identity.name_ko,row.q.name);
    assert.notEqual(links.find(x=>x.player_id===row.id).name_ko,row.q.name);
  }
  const m=structuredClone(men);
  const conflict=m.KAL.players.find(x=>x.playerId==='KVL-P-001827');
  assert.ok(conflict);
  {
    conflict.lastChangeSource=url+'999999';
    assert.ok(!evaluate(m).rows.find(x=>x.q===conflict).profilePath);
  }
});

test('December IDs stay unique across source masters, national links, export and reprojection',()=>{
  const expected=['안드레스 비예나','미힐 아이테비 아히','보이 아라네즈 아라비','이율리','곽명우',
    '오해솔','김윤우','오드리 박','김아중','김다솔'];
  const current=evaluate();
  const again=evaluate(men,women,links,current.players);
  const output=Object.values(JSON.parse(require('node:child_process').execFileSync(process.execPath,
    [require.resolve('../scripts/pro_current_master.cjs')]))).flat();
  for(const [i,name] of expected.entries()){
    const id='KVL-P-00'+(1817+i);
    assert.ok(!source.some(p=>p.system.player_id===id) && !links.some(n=>n.player_id===id));
    const row=current.rows.find(r=>r.q.name===name);
    if(!row || row.source!==row.registration || row.q.playerId) continue;
    assert.equal(row.playerId,id);
    assert.deepEqual(output.filter(r=>r[6]===id).map(r=>r[3]),[name]);
    for(const view of [current,again]){
      assert.deepEqual(view.players.filter(p=>p.system.player_id===id).map(p=>p.identity.name_ko),[name]);
      assert.equal(view.rows.find(r=>r.q===row.q).playerId,id);
    }
  }
});
test('unlinked registration requires original notice, draft evidence and an unused ID',()=>{
  const q=men.KEP.players.find(r=>r.name==='이율리');
  if(!q || q.lastChangeSource!==url+'159206') return;
  const linked=v=>v.rows.find(r=>r.q.name==='이율리')?.playerId;
  for(const patch of [{number:12},{registrationDate:''},{position:'S'},{lastChangeSource:url+'999999'}]){
    const m=structuredClone(men);
    Object.assign(m.KEP.players.find(r=>r.name===q.name),patch);
    assert.ok(!linked(evaluate(m)));
  }
  assert.ok(!linked(build(source,men,women,links,[],{registered:[]})));
  assert.ok(!linked(evaluate(men,women,links.concat({player_id:'KVL-P-001820'}))));
  assert.ok(!linked(evaluate(men,women,links,source.concat({system:{player_id:'KVL-P-001820'}}))));
  assert.ok(!linked(evaluate(men,women,links,source.concat({system:{player_id:'KVL-P-009999'},
    identity:{gender:'M',name_ko:q.name}}))));
});

test('reviewed pro split keeps original national owners and canonical birth dates',()=>{
  const result=evaluate();
  const again=evaluate(men,women,links,result.players);
  assert.deepEqual(again.aliases,result.aliases);
  const dates=new Map([['KVL-P-001608','1988-04-19'],['KVL-P-001513','2006-04-24']]);
  const unique=new Set();
  // A released player retains the migrated master ID but has no active team row.
  const migrated=result.players.filter(p=>p.system?.legacy_pro_id);
  assert.equal(migrated.length,26);
  const current=new Set(result.rows.map(r=>r.q.playerId));
  for(const p of migrated){
    const old=p.system.legacy_pro_id,id=p.system.player_id;
    const owner=links.find(n=>n.player_id===old);
    assert.ok(owner && owner.name_ko!==p.identity.name_ko);
    assert.equal(result.aliases.get(old),current.has(id)?id:undefined);
  }
  assert.equal(result.aliases.size,migrated.filter(p=>current.has(p.system.player_id)).length);
  for(const [old,id] of result.aliases){
    assert.ok(!unique.has(id));
    unique.add(id);
    const original=links.find(n=>n.player_id===old);
    const row=result.rows.find(r=>r.q.playerId===id);
    assert.equal(row.playerId,id);
    assert.equal(row.profilePath,'player.html?id='+id);
    assert.notEqual(original.name_ko,row.q.name);
    assert.deepEqual(result.canonicalLinks.find(n=>n.player_id===old),original);
    assert.ok(!result.players.some(p=>p.system.player_id===old));
    const profiles=result.players.filter(p=>p.system.player_id===id);
    assert.equal(profiles.length,1);
    assert.equal(profiles[0].identity.name_ko,row.q.name);
    const national=result.canonicalLinks.find(n=>n.player_id===id);
    if(dates.has(id)){
      assert.equal(national.name_ko,row.q.name);
      assert.equal(national.birth_date,dates.get(id));
      assert.equal(row.birth,dates.get(id));
    }else{
      assert.ok(!national);
      assert.match(id,/^KVL-P-0018(2[789]|[34]\d|50)$/);
    }
  }
  for(const row of result.rows.filter(r=>require('../assets/js/player-id-collision-quarantine-v1.js').isConflict(r.q.playerId))){
    if(row.profilePath)assert.ok(result.aliases.has(row.q.playerId));
  }
});
test('target conflicts and changed national evidence keep legacy identities separate',()=>{
  const row=v=>v.rows.find(r=>r.q.playerId==='KVL-P-001827');
  assert.ok(row(evaluate()));
  const other={player_id:'KVL-P-001827',name_ko:'Other'};
  assert.ok(!row(evaluate(men,women,links.concat(other))).playerId);
  assert.ok(!row(evaluate(men,women,links,source.concat({system:{player_id:other.player_id}}))).playerId);
  const changed=links.map(n=>n.player_id==='KVL-P-001608'?{...n,birth_date:'1980-01-01'}:n);
  assert.ok(!evaluate(men,women,changed).aliases.has('KVL-P-001635'));
});

// This verifies the current profile layer independently of the strict raw
// source check before pilot writes. No changes to that gate are implied.
test('current profiles preserve a single identity per national and domestic ID',()=>{
  const {players,canonicalLinks,rows}=evaluate();
  const known=new Map();
  function record(id,name,dob){
    assert.ok(id&&name);
    const identity=[name,dob||null];
    if(known.has(id))assert.deepEqual(identity,known.get(id),id);
    else known.set(id,identity);
  }
  for(const n of canonicalLinks)record(n.player_id,n.name_ko,n.birth_date);
  // International legacy records do not consistently carry competition_level.
  const international=new Set(require('../data/master/player_master_international_v1.json'));
  const internationalIds=new Set([...international].map(p=>p.system.player_id));
  for(const p of players){
    if(!international.has(p))record(p.system.player_id,p.identity.name_ko,p.identity.birth_date);
  }
  for(const r of rows){
    if(!r.playerId){assert.ok(r.reason,r.q.name);continue;}
    assert.ok(!internationalIds.has(r.playerId),r.q.name);
    assert.deepEqual(known.get(r.playerId),[r.q.name,r.birth||null],r.q.name);
  }
});
