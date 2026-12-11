'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const root=path.resolve(__dirname,'..'),read=p=>JSON.parse(fs.readFileSync(path.join(root,p),'utf8'));
const api=require('../assets/js/player-source-corrections-v2.js');
const pro='data/master/player_master_pro_vleague_2026_27_v1.json',uni='data/master/player_master_229_v2.json',roster='data/competitions/v-league-men-2026-27/rosters.json';
const baseline=p=>{
 const value=JSON.parse(execFileSync('git',['show','22cc3df84997b619eebfa062bf6ebbf4df968a60:'+p],{cwd:root,encoding:'utf8',maxBuffer:8*1024*1024}));
 if(p===roster){const current=JSON.parse(execFileSync('git',['show','6eecc1ee215c090f8a3d356cadfde5ba1daf6b18:'+p],{cwd:root,encoding:'utf8'}));const note = current.KAL.players[9].sourceNote;
  const suffix = ' 최신 공시가 검토 대기 상태여서 마지막 검증 명단을 유지합니다.';
  assert.ok(note.endsWith(suffix.repeat(42)));
  value.KAL.players[9].sourceNote = note.slice(0, -suffix.length * 41);}
 return value;
};

test('compiled reader, pinned preimages, exact owner-approved field changes and reserved IDs are verified together',()=>{
 assert.match(execFileSync('python3',['scripts/build_player_corrections_v2.py','--check'],{cwd:root,encoding:'utf8'}),/PLAYER_CORRECTIONS_OK/);
});
test('all 32 professional identities get unique new IDs without changing identity, affiliation, history or source',async()=>{
 const raw=read(pro),before=structuredClone(raw),historical=baseline(pro),actual=await api.project(pro,raw);
 assert.deepEqual(raw,before);assert.deepEqual(actual,raw);assert.equal(actual.length,historical.length);
 assert.equal(new Set(actual.map(p=>p.system.player_id)).size,raw.length);
 for(let i=0;i<actual.length;i++){
  const p=structuredClone(actual[i]),original=historical[i],r=api.registry.id_corrections.find(x=>x.old_id===original.system.player_id);
  if(r){assert.equal(p.system.player_id,r.new_id);assert.equal(p.system.legacy_player_id,r.old_id);p.system.player_id=r.old_id;delete p.system.legacy_player_id;}
  assert.deepEqual(p,original);
 }
 for(const id of ['KVL-P-001635','KVL-P-001646'])assert.equal(actual.find(p=>p.system.legacy_player_id===id).identity.birth_date,'','Unknown DOB stays unknown');
});
test('three official name corrections preserve IDs, DOB, affiliations and every other original field',async()=>{
 const current=read(uni),raw=baseline(uni),actual=await api.project(uni,current);
 assert.deepEqual(actual,current);
 for(let i=0;i<raw.length;i++){
  const p=structuredClone(actual[i]),r=api.registry.name_corrections.find(r=>r.id===p.system.player_id);
  if(r){assert.equal(p.identity.name_ko,r.after);assert.equal(p.identity.birth_date,r.dob);p.identity.name_ko=r.before;if(raw[i].identity.name_native===r.before)p.identity.name_native=r.before;}
  assert.deepEqual(p,raw[i]);
 }
});
test('corrected raw sources and their guarded public reads both have unique canonical identities',async()=>{
 const known=new Map();
 for(const source of ['data/national/player_id_links_v1.json',uni,'data/master/player_master_school_v1.json',pro]){
  const input=read(source),raw=await api.project(source,input),rows=raw.links||raw.players||raw;
  assert.deepEqual(raw,input,'The raw source itself must already be corrected');
  for(const p of rows){
   const id=p.player_id||p.system.player_id,identity=p.identity||p,tuple=[identity.name_ko,identity.birth_date||null];
   if(known.has(id))assert.deepEqual(tuple,known.get(id));else known.set(id,tuple);
  }
 }
});
test('all current linked professional rows resolve the same public identity and retain registration evidence',async()=>{
 const raw=baseline(roster),current=read(roster),actual=await api.project(roster,current),profiles=await api.project(pro,read(pro));let changed=0;
 assert.deepEqual(actual,current);
 const returnNotices = new Map([['HDC', 159741], ['WRC', 159395], ['KBI', 159303], ['SFB', 159851]]);
 for (const [team, roster] of Object.entries(actual)) {
  const noticeId = returnNotices.get(team);
  const returnUrl = noticeId && 'https://kovo.co.kr/news/official-notices/' + noticeId;
  const added = roster.players.filter(player => returnUrl && player.registrationSource === returnUrl);
  assert.equal(added.length, noticeId ? 1 : 0);
  for (const player of added) assert.equal(player.playerId, null);

  const existing = roster.players.filter(player => !added.includes(player));
  assert.equal(existing.length, raw[team].players.length);
  for (const [index, row] of existing.entries()) {
   const player = structuredClone(row);
   if (player.legacyPlayerId) {
    changed++;
    const profile = profiles.find(entry => entry.system.player_id === player.playerId);
    assert.equal(profile.identity.name_ko, player.name);
    assert.equal(profile.identity.birth_date || null, player.dob || null);
    player.playerId = player.legacyPlayerId;
    delete player.legacyPlayerId;
   }
   assert.deepEqual(player, raw[team].players[index]);
  }
 }
 assert.equal(changed,32);
});
test('source edits, duplicate rows and existing use of a proposed ID fail closed',async()=>{
 for(const mutation of [a=>{a.find(p=>p.system.player_id==='KVL-P-001817').identity.name_ko='different'},a=>{a.push(structuredClone(a.find(p=>p.system.player_id==='KVL-P-001817')))},a=>{a.find(p=>!p.system.legacy_player_id).system.player_id='KVL-P-001817'}]){
  const raw=read(pro);mutation(raw);await assert.rejects(api.project(pro,raw),/PLAYER_CORRECTION_/);
 }
});
test('a mismatched current roster ID cannot silently link to the new professional identity',async()=>{
 for(const key of ['name','dob','registrationSource']){
  const raw=read(roster),p=raw.WRC.players.find(x=>x.playerId==='KVL-P-001843');p[key]='different';
  await assert.rejects(api.project(roster,raw),/ROSTER_IDENTITY_MISMATCH/);
 }
});
test('unapplied legacy inputs and forged legacy aliases are rejected rather than repaired during reads',async()=>{
 for(const file of [pro,uni,roster])await assert.rejects(api.project(file,baseline(file)),/PLAYER_CORRECTION_/);
 const raw=read(roster),p=raw.KAL.players.find(x=>x.playerId==='KVL-P-001817');p.legacyPlayerId='KVL-P-001621';
 await assert.rejects(api.project(roster,raw),/ROSTER_IDENTITY_MISMATCH/);
});
test('all 64 existing name lookup links resolve the correct canonical professional row',()=>{
 const before=baseline('data/master/player_link_index_v1.json'),after=read('data/master/player_link_index_v1.json');let changed=0;
 const profiles=read(pro),byOld=new Map(api.registry.id_corrections.map(r=>[r.old_id,r]));
 for(const [key,row] of Object.entries(before)){
  const r=byOld.get(row.player_id),actual=after[key];
  if(r){changed++;assert.deepEqual(actual,{...row,player_id:r.new_id});const p=profiles.find(p=>p.system.player_id===actual.player_id);assert.equal(p.identity.birth_date||null,row.dob||null);}
  else assert.deepEqual(actual,row);
 }
 assert.equal(changed,64);assert.deepEqual(Object.keys(after),Object.keys(before));
});
test('all 32 old IDs remain quarantined; no member-store or global ID-only migration is offered',()=>{
 const quarantine=require('../assets/js/player-id-collision-quarantine-v1.js');
 assert.equal(quarantine.collisionIds.length,32);
 for(const r of api.registry.id_corrections){assert.ok(quarantine.isConflict(r.old_id));assert.ok(!quarantine.isConflict(r.new_id));assert.equal(api.proId(r.old_id),r.new_id);}
 for(const key of ['migrate','write','supabase','localStorage'])assert.equal(api[key],undefined);
});
test('HTTP projection only intercepts same-origin GETs for its exact public source allowlist',async()=>{
 let calls=[];const win={location:{href:'https://kvolleylab.com/players.html',origin:'https://kvolleylab.com'},fetch:async(input,init)=>{calls.push({input,init});return new Response(JSON.stringify(read(uni)),{status:200,headers:{etag:'old','content-length':'1'}})}};
 api.install(win);const request=new Request('https://kvolleylab.com/'+uni);
 const response=await win.fetch(request);assert.equal(response.headers.get('etag'),null);assert.equal((await response.json())[8].identity.name_ko,'여광우');
 const post={method:'POST',body:'unchanged'},before=calls.length;await win.fetch('/'+uni,post);assert.equal(calls.length,before+1);assert.equal(calls.at(-1).init,post);
 const remote=await win.fetch('https://example.com/'+uni);assert.equal(remote.headers.get('etag'),'old');
 const other=await win.fetch('/data/private-notes.json');assert.equal(other.headers.get('etag'),'old');
});
