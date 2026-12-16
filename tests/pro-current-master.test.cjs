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
      if (!row[6]) assert.equal(row[10],'');
      else {
        assert.ok(!seen.has(row[6]));
        seen.add(row[6]);
        assert.equal(row[10],'https://kvolleylab.com/player.html?id='+row[6]);
      }
    }
  }
});
