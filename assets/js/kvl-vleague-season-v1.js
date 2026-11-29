/* Approved public season routing only. Never activates a publisher or writes data. */
(function(root,factory){
 'use strict';
 const api=factory();
 if(typeof module==='object'&&module.exports)module.exports=api;
 else root.KVLVLeagueSeasonV1=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
 'use strict';
 const DEFAULT_SEASON='2026-27',MANIFEST_PATH='/config/automation/vleague-active-public.json';
 function season(value){
  if(typeof value!=='string'||!/^20\d{2}-\d{2}$/.test(value))return false;
  return Number(value.slice(5))===(Number(value.slice(0,4))+1)%100;
 }
 function validate(manifest){
  if(!manifest||manifest.schema_version!==1||manifest.active!==true||!season(manifest.season))return false;
  const previous=manifest.previous_season===undefined?DEFAULT_SEASON:manifest.previous_season;
  if(!season(previous)||previous>manifest.season)return false;
  if(typeof manifest.approval_reference!=='string'||!/^https:\/\/github\.com\/kvolleylab\/kvolleylab\/(?:pull\/\d+|actions\/runs\/\d+)(?:#[-\w]+)?$/.test(manifest.approval_reference))return false;
  if(![manifest.starts_at,manifest.ends_at].every(x=>typeof x==='string'&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:Z|\+09:00)$/.test(x)&&Number.isFinite(Date.parse(x))))return false;
  return manifest.starts_at.slice(0,4)===manifest.season.slice(0,4)&&Number(manifest.ends_at.slice(0,4))===Number(manifest.season.slice(0,4))+1&&Date.parse(manifest.starts_at)<Date.parse(manifest.ends_at);
 }
 function select(manifest,now=Date.now()){
  if(!validate(manifest)||!Number.isFinite(now))return DEFAULT_SEASON;
  // Ending automation does not erase the most recent season or send visitors
  // back to the old season. Explicit archive URLs never pass through selection.
  return now<Date.parse(manifest.starts_at)?manifest.previous_season||DEFAULT_SEASON:manifest.season;
 }
 function slug(value,gender){
  if(!season(value)||!['men','women'].includes(gender))throw Error('Invalid V-League route');
  return 'v-league-'+gender+'-'+value;
 }
 function createLoader(options={}){
  const fetcher=options.fetch||globalThis.fetch?.bind(globalThis);
  const clock=options.now||Date.now,wait=options.setTimeout||setTimeout,clear=options.clearTimeout||clearTimeout;
  let pending;
  return function load(){
   if(!pending)pending=(async()=>{
    if(typeof fetcher!=='function')return DEFAULT_SEASON;
    const controller=new AbortController();let timer;
    try{
     // A timeout also bounds a fetch shim that ignores AbortSignal.
     return await Promise.race([
      (async()=>{
       const response=await fetcher(MANIFEST_PATH,{cache:'no-store',redirect:'error',credentials:'omit',signal:controller.signal});
       return response.ok?select(await response.json(),clock()):DEFAULT_SEASON;
      })(),
      new Promise((_,reject)=>{timer=wait(()=>{controller.abort();reject(Error('Season lookup timed out'));},5000);})
     ]);
    }catch{return DEFAULT_SEASON;}
    finally{if(timer!==undefined)clear(timer);}
   })();
   return pending;
  };
 }
 return Object.freeze({DEFAULT_SEASON,MANIFEST_PATH,validate,select,slug,createLoader,load:createLoader()});
});
