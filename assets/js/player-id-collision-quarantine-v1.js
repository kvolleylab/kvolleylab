/* 2026-27 legacy KVL-P collision quarantine.
   32 legacy IDs overlap earlier national/common registries and the pro MASTER,
   referring to different people. Original IDs remain quarantined even when a source-qualified public projection
   has a new ID. Private records are never automatically reassigned. */
(function(root,factory){
 const api=factory();
 if(typeof module==='object'&&module.exports)module.exports=api;
 else root.KVLPlayerIdCollisionV1=api;
})(typeof window==='object'?window:globalThis,function(){
 'use strict';
 const collisionIds=Object.freeze(Array.from({length:32},(_,i)=>
  'KVL-P-'+String(1620+i).padStart(6,'0')));
 const frozen=new Set(collisionIds);
 const isConflict=id=>frozen.has(String(id||''));
 const validScope=scope=>scope==='pro'||scope==='national';
 function profileUrl(id,kind){
  const url='player.html?id='+encodeURIComponent(id);
  if(isConflict(id)&&kind==='pro')return url+'&scope=pro';
  if(isConflict(id)&&kind==='national')return url+'&scope=national';
  return url;
 }
 return Object.freeze({collisionIds,isConflict,validScope,profileUrl});
});
