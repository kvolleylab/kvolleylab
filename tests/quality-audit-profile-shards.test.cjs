'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const {selector,partition,SHARDS}=require('../scripts/quality_audit/profile_shards.cjs');
const env=index=>({KVL_AUDIT_PROFILE_SHARD_INDEX:String(index),KVL_AUDIT_PROFILE_SHARD_COUNT:String(SHARDS)});
test('default selection preserves the full ordered catalog and does not opt into a shard',()=>{
 const catalog=Array.from({length:2013},(_,i)=>({playerId:'test-'+i}));
 const result=partition(catalog,{});
 assert.equal(result.selected,catalog);assert.equal(result.shard,null);
 assert.equal(result.evidence.profile_total,2013);assert.equal(result.evidence.profile_selected,2013);
});
test('eight shards are an exact disjoint partition for current and expanding catalog sizes',()=>{
 for(const size of [0,1,7,8,9,1842,2013,2500]){
  const catalog=Array.from({length:size},(_,i)=>({playerId:'test-'+i}));
  const selections=Array.from({length:SHARDS},(_,i)=>partition(catalog,env(i)));
  const covered=selections.flatMap(s=>s.selected.map(p=>p.playerId));
  assert.equal(covered.length,size);assert.equal(new Set(covered).size,size);
  assert.deepEqual(new Set(covered),new Set(catalog.map(p=>p.playerId)));
  assert.equal(new Set(selections.map(s=>s.evidence.profile_catalog_sha256)).size,1);
  selections.forEach((s,i)=>{assert.deepEqual(s.selected,catalog.filter((_,j)=>j%SHARDS===i));assert.equal(s.evidence.profile_shard_index,i);assert.equal(s.evidence.profile_selected,s.selected.length);assert.equal(s.evidence.profile_total,size);});
 }
});
test('partial, unsupported, out-of-range and noncanonical selectors fail closed',()=>{
 for(const bad of [{KVL_AUDIT_PROFILE_SHARD_INDEX:'0'}, {KVL_AUDIT_PROFILE_SHARD_COUNT:'8'},
   {...env(0),KVL_AUDIT_PROFILE_SHARD_INDEX:'8'}, {...env(0),KVL_AUDIT_PROFILE_SHARD_INDEX:'-1'},
   {...env(0),KVL_AUDIT_PROFILE_SHARD_INDEX:'00'}, {...env(0),KVL_AUDIT_PROFILE_SHARD_INDEX:0},
   {...env(0),KVL_AUDIT_PROFILE_SHARD_COUNT:'1'}, {...env(0),KVL_AUDIT_PROFILE_SHARD_COUNT:'08'},
   {...env(0),KVL_AUDIT_PROFILE_SHARD_COUNT:''}])assert.throws(()=>selector(bad));
});
test('catalog order and selected identities are bound into distinct hashes',()=>{
 const catalog=Array.from({length:19},(_,i)=>({playerId:'test-'+i}));
 const first=partition(catalog,env(0));
 assert.notEqual(first.evidence.profile_catalog_sha256,partition([...catalog].reverse(),env(0)).evidence.profile_catalog_sha256);
 assert.notEqual(first.evidence.profile_selected_ids_sha256,partition(catalog,env(1)).evidence.profile_selected_ids_sha256);
});
