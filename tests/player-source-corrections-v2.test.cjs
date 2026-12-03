'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const root=path.resolve(__dirname,'..'),read=p=>JSON.parse(fs.readFileSync(path.join(root,p),'utf8'));
const api=require('../assets/js/player-source-corrections-v2.js');
const pro='data/master/player_master_pro_vleague_2026_27_v1.json',uni='data/master/player_master_229_v2.json',roster='data/competitions/v-league-men-2026-27/rosters.json';

test('compiled projection, immutable original hashes and reserved IDs are verified together',()=>{
 assert.match(execFileSync('python3',['scripts/build_player_corrections_v2.py','--check'],{cwd:root,encoding:'utf8'}),/PLAYER_CORRECTIONS_OK/);
});
test('all 32 professional identities get unique new IDs without changing identity, affiliation, history or source',async()=>{
 const raw=read(pro),before=structuredClone(raw),actual=await api.project(pro,raw);
 assert.deepEqual(raw,before);assert.equal(actual.length,raw.length);
 assert.equal(new Set(actual.map(p=>p.system.player_id)).size,raw.length);
 for(let i=0;i<actual.length;i++){
  const p=structuredClone(actual[i]),original=raw[i],r=api.registry.id_corrections.find(x=>x.old_id===original.system.player_id);
  if(r){assert.equal(p.system.player_id,r.new_id);assert.equal(p.system.legacy_player_id,r.old_id);p.system.player_id=r.old_id;delete p.system.legacy_player_id;}
  assert.deepEqual(p,original);
 }
 for(const id of ['KVL-P-001635','KVL-P-001646'])assert.equal(actual.find(p=>p.system.legacy_player_id===id).identity.birth_date,'','Unknown DOB stays unknown');
});
test('three official name corrections preserve IDs, DOB, affiliations and every other original field',async()=>{
 const raw=read(uni),actual=await api.project(uni,raw);
 for(let i=0;i<raw.length;i++){
  const p=structuredClone(actual[i]),r=api.registry.name_corrections.find(r=>r.id===p.system.player_id);
  if(r){assert.equal(p.identity.name_ko,r.after);assert.equal(p.identity.birth_date,r.dob);p.identity.name_ko=r.before;if(raw[i].identity.name_native===r.before)p.identity.name_native=r.before;}
  assert.deepEqual(p,raw[i]);
 }
});
test('effective public projections are unique across all four original registry sources',async()=>{
 const known=new Map();
 for(const source of ['data/national/player_id_links_v1.json',uni,'data/master/player_master_school_v1.json',pro]){
  const raw=await api.project(source,read(source)),rows=raw.links||raw.players||raw;
  for(const p of rows){
   const id=p.player_id||p.system.player_id,identity=p.identity||p,tuple=[identity.name_ko,identity.birth_date||null];
   if(known.has(id))assert.deepEqual(tuple,known.get(id));else known.set(id,tuple);
  }
 }
});
test('all current linked professional rows resolve the same public identity and retain registration evidence',async()=>{
 const raw=read(roster),actual=await api.project(roster,raw),profiles=await api.project(pro,read(pro));let changed=0;
 for(const [team,r] of Object.entries(actual))for(let i=0;i<r.players.length;i++){
  const p=structuredClone(r.players[i]),old=raw[team].players[i];
  if(p.legacyPlayerId){changed++;const profile=profiles.find(x=>x.system.player_id===p.playerId);assert.equal(profile.identity.name_ko,p.name);assert.equal(profile.identity.birth_date||null,p.dob||null);p.playerId=p.legacyPlayerId;delete p.legacyPlayerId;}
  assert.deepEqual(p,old);
 }
 assert.equal(changed,32);
});
test('source edits, duplicate rows and existing use of a proposed ID fail closed',async()=>{
 for(const mutation of [a=>{a.find(p=>p.system.player_id==='KVL-P-001620').identity.name_ko='different'},a=>{a.push(structuredClone(a.find(p=>p.system.player_id==='KVL-P-001620')))},a=>{a[0].system.player_id='KVL-P-001817'}]){
  const raw=read(pro);mutation(raw);await assert.rejects(api.project(pro,raw),/PLAYER_CORRECTION_/);
 }
});
test('a mismatched current roster ID cannot silently link to the new professional identity',async()=>{
 for(const key of ['name','dob','registrationSource']){
  const raw=read(roster),p=raw.WRC.players.find(x=>x.playerId==='KVL-P-001646');p[key]='different';
  await assert.rejects(api.project(roster,raw),/ROSTER_IDENTITY_MISMATCH/);
 }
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
