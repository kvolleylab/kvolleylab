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
  const conflict=m.KAL.players.find(x=>x.playerId==='KVL-P-001620');
  if (conflict) {
    conflict.lastChangeSource=url+'999999';
    assert.ok(!evaluate(m).rows.find(x=>x.q===conflict).profilePath);
  }
});
