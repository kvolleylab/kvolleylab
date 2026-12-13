import test from 'node:test';
import assert from 'node:assert/strict';
import {readProfile} from '../supabase/functions/admin-player-workspace/scouting.mjs';
import {volleyboxKey,linkedPlayer,scoutSearchRow} from '../assets/js/private-scouting-v1.mjs';
import {searchPlayers} from '../assets/js/player-workspace-core.mjs';

test('direct Volleybox links keep the player ID, including aliases and gendered domains',()=>{
 for(const [vb,key] of [['https://volleybox.net/ko/example-player-p47/?ref=x','men:47'],['https://women.volleybox.net/example-player-p47','women:47']]){
  const row=readProfile({vb});assert.equal(row.vbKey,key);assert.equal(volleyboxKey(vb),key);
  assert.equal(row.profile.name,'example player');
 }
 assert.equal(readProfile({vb:'https://volleybox.net/search?q=x'}),null);
 assert.equal(readProfile({name:'Kim'}),null);
 assert.ok(readProfile({name:'Kim',club:'First club'}));
});
test('one verified identity links privately, conflicts and ambiguous IDs stay separate',()=>{
 const vb='https://volleybox.net/kim-p47',p={id:'KVL-P-000123',volleybox:vb,gender:'M',birthDate:'2000-06-01'};
 assert.equal(linkedPlayer({vb},[p],()=>false),p);
 assert.equal(linkedPlayer({vb,gender:'W'},[p],()=>false),null);
 assert.equal(linkedPlayer({vb},[p,p],()=>false),null);
 assert.equal(linkedPlayer({linked_id:p.id},[p],()=>true),null);
 assert.equal(linkedPlayer({name:'Kim'},[p],()=>false),null);
 assert.equal(linkedPlayer({vb:'https://women.volleybox.net/kim-p47'},[p],()=>false),null);
});
test('private rows support club, country and position searches',()=>{
 const row=scoutSearchRow({id:'private',profile:readProfile({name:'Kim',club:'First club',position:'OH',league:'CVL',country:'중국'}).profile});
 assert.equal(searchPlayers([row],{q:'중국 CVL',position:'OH'}).length,1);
});

test('private SQL actions preserve first observation and enforce ownership, deduplication and revision', {
 skip:!process.env.KVL_PGLITE_PATH
},async()=>{
 const {PGlite}=await import(process.env.KVL_PGLITE_PATH);
 const {readFile}=await import('node:fs/promises');
 const {scoutingAction}=await import('../supabase/functions/admin-player-workspace/scouting.mjs');
 const db=new PGlite(),a=crypto.randomUUID(),b=crypto.randomUUID(),id=crypto.randomUUID();
 const sql=async(parts,...values)=>(await db.query(parts.reduce((q,s,i)=>q+(i?'$'+i:'')+s,''),values)).rows;
 const run=(user,action,body={})=>scoutingAction(sql,user,{expected_owner:user,action,...body});
 try{
  await db.exec('create schema kvl_admin_private;create schema auth;create role anon;create role authenticated;create table auth.users(id uuid primary key)');
  await db.query('insert into auth.users values ($1),($2)',[a,b]);
  await db.exec(await readFile(new URL('../supabase/migrations/20261209080212_private_scouted_players.sql',import.meta.url),'utf8'));
  const profile={vb:'https://volleybox.net/example-p11',club:'Paris',season:'2026-27',memo:'serve',video:'https://example.org/video'};
  const pair=await Promise.all([id,crypto.randomUUID()].map(id=>run(a,'scout_add',{id,profile})));
  assert.equal(pair[0][1].id,pair[1][1].id);
  const saved=pair[0][1].id;
  assert.equal((await run(b,'scout_list'))[1].items.length,0);
  assert.equal((await run(b,'scout_delete',{id:saved,revision:1}))[0],409);
  assert.equal((await run(b,'scout_add',{id,profile,expected_owner:a}))[0],403);
  assert.equal((await run(a,'scout_edit',{id:saved,revision:1,profile:{...profile,club:'Seoul',linked_id:'KVL-P-000123'}}))[0],200);
  assert.equal((await run(a,'scout_edit',{id:saved,revision:1,profile}))[0],409);
  const [row]=(await run(a,'scout_list'))[1].items;
  assert.equal(row.first_club,'Paris');assert.equal(row.first_season,'2026-27');assert.equal(row.profile.club,'Seoul');
  assert.equal(row.profile.memo,'serve');assert.equal(row.profile.video,profile.video);
  await db.exec('set role authenticated');
  await assert.rejects(db.query('select * from kvl_admin_private.scouted_players'));
 }finally{await db.close()}
});
