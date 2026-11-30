'use strict';
// Pure selection only. Every default profile assertion remains in the test.
const {createHash}=require('node:crypto');
const SHARDS=8;
function selector(env={}) {
 const index=env.KVL_AUDIT_PROFILE_SHARD_INDEX,count=env.KVL_AUDIT_PROFILE_SHARD_COUNT;
 if(index===undefined&&count===undefined)return null;
 if(typeof index!=='string'||typeof count!=='string'||!/^[0-7]$/.test(index)||count!==String(SHARDS))
  throw new TypeError('Profile shard requires index 0..7 and count 8');
 return {index:Number(index),count:SHARDS};
}
const sha=value=>createHash('sha256').update(JSON.stringify(value)).digest('hex');
function partition(catalog,env={}) {
 if(!Array.isArray(catalog))throw new TypeError('Catalog array required');
 const selectedBy=selector(env),selected=selectedBy?catalog.filter((_,index)=>index%selectedBy.count===selectedBy.index):catalog;
 const ids=catalog.map(p=>p.playerId);
 return {selected,shard:selectedBy,evidence:{
  profile_total:catalog.length,profile_selected:selected.length,profile_catalog_sha256:sha(ids),
  profile_selected_ids_sha256:sha(selected.map(p=>p.playerId)),
  profile_shard_index:selectedBy?.index??0,profile_shard_count:selectedBy?.count??1
 }};
}
module.exports={SHARDS,selector,partition};
