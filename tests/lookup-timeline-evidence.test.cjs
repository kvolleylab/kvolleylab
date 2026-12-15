'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const read=file=>fs.readFileSync(path.resolve(__dirname,'..',file),'utf8');
const json=file=>JSON.parse(read('data/'+file+'.json'));
const university=json('master/player_master_229_v2'),international=json('master/player_master_international_v1');
const pro=json('master/player_master_pro_vleague_2026_27_v1'),history=json('timeline/player_timeline_v1');
const lookup=json('master/player_link_index_v1');
const detail=read('assets/js/player-detail-v2.js');
const events=vm.runInNewContext(detail.slice(detail.indexOf('function snapshotEvents('),detail.indexOf('function renderTimeline('))+';snapshotEvents');
const linker=read('assets/js/player-linker.js');
const key=vm.runInNewContext(linker.slice(linker.indexOf('const key='),linker.indexOf('async function read('))+';key');
function mapped(p){
 const old=p.system.player_id;
 return {...p,system:{...p.system,legacy_player_id:old,player_id:old.replace('KVL-P-','KVL-I-')}};
}
test('every lookup label is a unique source alias and only contains three reviewed fields',()=>{
 const keys=new Set(),missing=new Set(),players=new Set();
 let domestic=0,overseas=0;
 for(const [alias,row] of Object.entries(lookup)){
  assert.deepEqual(Object.keys(row).sort(),['dob','name','player_id']);
  const label=key(alias);
  assert.ok(label&&!keys.has(label));keys.add(label);
  const matches=[...international,...pro].filter(p=>p.system.player_id===row.player_id);
  assert.equal(matches.length,1);
  const p=matches[0],i=p.identity,names=[i.name_ko,i.name_en,i.name_native];
  assert.ok(names.includes(row.name)&&names.map(key).includes(label));
  assert.equal(row.dob,i.birth_date);
  if(!row.dob)missing.add(row.player_id);
  players.add(row.player_id);
  if(international.includes(p))overseas++;else domestic++;
 }
 assert.deepEqual([keys.size,players.size,domestic,overseas,missing.size],[939,470,497,442,6]);
});
test('all 450 snapshots match their source and do not cross namespaces',()=>{
 assert.equal(history.length,450);
 let active=0,reserve=0;
 for(const p of [...university,...international]){
  const intl=international.includes(p),profile=intl?mapped(p):p;
  const row=history.find(r=>r.player_id===p.system.player_id);
  assert.deepEqual(Object.keys(row).sort(),['events','player_id','updated_at']);
  assert.equal(row.updated_at,'2026-07-13');
  const result=events(profile,history);
  assert.equal(result.length,1);
  const e=result[0],org=e.organization;
  if(intl){
   assert.ok(['Active','Reserve'].includes(p.volleyball.entry_status));
   if(p.volleyball.entry_status==='Active')active++;else reserve++;
   assert.equal(events(p,history).length,0);
   assert.equal(events({...p,system:{...p.system,competition_level:'middle_school'}},history).length,0);
  }
  assert.deepEqual(row.events,[{
   event_id:row.player_id+'-TL-001',start_date:'2026-01-01',end_date:'',year:2026,
   event_type:intl?'national_team':'education_team',organization:org,
   team:intl?org+' 남자대표팀':org,position:intl?p.volleyball.position:'',status:'current',
   note:intl?'2026 VNL 대표팀 엔트리 기준 · '+p.volleyball.entry_status:'2026 대학부 공개 명단 기준',
   source_ids:p.source_ids
  }]);
  assert.equal(events({...profile,source_ids:[]},history).length,0);
  assert.equal(events(profile,[row,row]).length,0);
 }
 assert.deepEqual([active,reserve],[200,21]);
});
test('VNL v25 membership requires one official URL and DOB in the right country',()=>{
 const lookup=vm.runInNewContext(detail.slice(detail.indexOf('function verifiedEntry('),detail.indexOf('// Historical snapshots'))+';verifiedEntry');
 const data=json('competitions/vnl-men-2026/data');
 const counts={Active:0,Reserve:0,unknown:0},changed=[];
 for(const p of international){
  const actual=lookup(p,data);
  counts[actual||'unknown']++;
  if(actual&&actual!==p.volleyball.entry_status)changed.push(p.system.player_id.slice(-3));
  assert.equal(lookup({...p,identity:{birth_date:'1900-01-01'}},data),'');
  assert.equal(lookup(p,{}),'');
 }
 assert.deepEqual(counts,{Active:153,Reserve:25,unknown:43});
 assert.deepEqual(changed.sort(),['349','367','381','386']);
 const first=international[0],row=data.rosters.ARG.players.find(r=>r.vnlProfile===first.links.fivb_profile);
 assert.ok(row);
 assert.equal(lookup(first,{rosters:{ARG:{players:[row,row]}}}),'');
});

test('U-League names use the reviewed master, without losing primary positions',()=>{
 const teams=json('competitions/university-league-men-2026/rosters');
 const ids=new Set(),master=new Map(university.map(x=>[x.system.player_id,x]));
 for(const t of Object.values(teams))for(const p of t.players){
  assert.ok(!ids.has(p.playerId));ids.add(p.playerId);
  const m=master.get(p.playerId),r=m.current_roster;
  assert.deepEqual([p.name,p.en,p.number,p.club.name,p.dob,p.heightCm,p.position],
   [m.identity.name_ko,m.identity.name_ko,r.jersey_number,r.school_name,m.identity.birth_date,
    m.physical.height_cm,r.position.split('/')[0]]);
 }
 assert.equal(ids.size,229);
});
test('KOVO display dates require a unique season row and never change identity',()=>{
 const display=vm.runInNewContext(detail.slice(detail.indexOf('function kovoDisplayBirth('),detail.indexOf('// A personal profile'))+';kovoDisplayBirth');
 const reviews=json('team-rosters/v-league/kovo-profile-reviews-2026-27');
 const dates={'최민호':'1988-04-19','하승우':'1995-06-02','박상우':'2003-08-08','정호영':'2001-08-23','표승주':'1992-08-07','김채원':'1997-08-15'};
 const players=pro.filter(p=>!p.identity.birth_date);
 assert.equal(players.length,6);
 for(const p of players){
  const orig=JSON.stringify(p),name=p.identity.name_ko;
  const roster=json('competitions/v-league-'+(p.identity.gender==='M'?'men':'women')+'-2026-27/rosters');
  const expected=dates[name]+(name==='김채원'?' (KOVO 표기 · 음력/양력 미표기)':' (KOVO 표기)');
  assert.equal(display(p,roster,reviews),expected);
  assert.equal(display(p,roster,{...reviews,players:reviews.players.concat(reviews.players)}),'');
  assert.equal(display(p,roster,{...reviews,season:'2027-28'}),'');
  assert.equal(display(p,{},reviews),'');
  assert.equal(display(p,roster,{}),'');
  assert.equal(display({...p,system:{...p.system,competition_level:'national'}},roster,reviews),'');
  assert.equal(JSON.stringify(p),orig);
 }
});
