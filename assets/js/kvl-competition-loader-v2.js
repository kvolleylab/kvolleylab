/* Loads normalized competition data into the same shared shell/controller/components. */
(async()=>{'use strict';
 const body=document.body,config=window.KVL_COMPETITION_PAGE_V2||{};
 try{
  let data=window.KVL_COMPETITION_V2_DATA;
  const readJSON=async url=>{const requestURL=new URL(url,location.href);if(/\/v-league-(men|women)-2026-27\//.test(requestURL.pathname))requestURL.searchParams.set('kvlPoll',Math.floor(Date.now()/60000));const response=await fetch(requestURL,{cache:'no-store'});if(!response.ok)throw Error('Competition JSON: '+response.status);return response.json();};
  if(config.collectionRoot){
   const contract=window.KVLCompetitionConfigV2,modules=window.KVLCompetitionModulesV2;
   const route=contract.locationFor(location.href,config.collectionRoot);
   const definition=await readJSON(route.configURL),errors=contract.validate(definition,{slug:route.slug});
   if(errors.length)throw Error(errors.join('; '));
   for(const module of definition.modules||[])if(!modules.has(module.id))throw Error('Unregistered module: '+module.id);
   const definitions=definition.modules||[];
   const [source,...payloads]=await Promise.all([definition.data,...definitions.map(m=>m.source)].map(file=>readJSON(new URL(file,route.base))));
   data=modules.apply(contract.assemble(definition,source,route),definitions,payloads);
  }
  const originalRosterData=data;
  if(config.collectionRoot&&/^KVL-COMP-VLEAGUE-[MW]-2026-27$/.test(String(data?.competitionId||''))&&window.KVLVLeagueDraftBridgeV1){
   try{
    const validated=await window.KVLVLeagueDraftBridgeV1.load();
    data=window.KVLVLeagueDraftBridgeV1.reconcileCurrent(data,validated);
   }catch(e){
    console.warn('V-League player profile evidence unavailable; official roster unchanged',e);
   }
  }
  if(config.collectionRoot&&window.KVLVLeagueRosterV2?.isTarget(data)){
   try{data={...data,kovoReviews:await window.KVLVLeagueRosterV2.loadReviews(originalRosterData)}}
   catch(error){console.warn('KOVO profile review unavailable',error)}
  }
  if(config.source){const response=await fetch(new URL(config.source,location.href));if(!response.ok)throw Error('Competition data: '+response.status);data=await response.json();}
  if(typeof window.KVLCompetitionAdapterV2==='function')data=await window.KVLCompetitionAdapterV2(data);
  if(String(data?.competitionFamily||data?.family||'').toLowerCase()==='domestic'&&window.KVLSchoolLogos){await window.KVLSchoolLogos.ready;data=window.KVLSchoolLogos.decorate(data);}
  const api=window.KVLCompetitionDataV2,errors=api.validate(data||{},{production:config.production===true});if(errors.length)throw Error(errors.join('; '));
  window.KVL_COMPETITION_V2_DATA=api.normalize(data);body.dataset.kvlRenderState='loading';
  window.KVLCompetitionShellV2.ensureShell();window.KVLCompetitionTemplateV2.apply();window.KVLCompetitionComponentsV2.render();
  window.KVLDomesticHomeV2?.apply(window.KVL_COMPETITION_V2_DATA);
  body.dataset.kvlRenderState='loading';
  if(config.collectionRoot){
   const d=window.KVL_COMPETITION_V2_DATA,title=d.seo.title||`${d.displayName} | K-Volley Lab`;
   for(const [property,value] of Object.entries({'og:type':'website','og:title':title,'og:description':d.seo.description||d.officialName,'og:url':d.seo.canonical,'og:image':d.hero.pcImage?new URL(d.hero.pcImage,location.href).href:''})){
    let meta=document.querySelector(`meta[property="${property}"]`);if(!meta){meta=document.createElement('meta');meta.setAttribute('property',property);document.head.appendChild(meta);}meta.content=value;
   }
   let canonical=document.querySelector('link[rel="canonical"]');if(!canonical){canonical=document.createElement('link');canonical.rel='canonical';document.head.appendChild(canonical);}canonical.href=d.seo.canonical;
  }
  const shell=document.querySelector('[data-kvl-shell]');
  shell.hidden=false;
  body.dataset.kvlRenderState='loading';
  const frame=()=>new Promise(resolve=>requestAnimationFrame(resolve));
  if(document.fonts?.ready){
    try{await Promise.race([document.fonts.ready,new Promise(resolve=>setTimeout(resolve,120))]);}catch{}
  }
  await frame();await frame();
  body.dataset.kvlRenderState='ready';
 }catch(error){console.error(error);body.dataset.kvlRenderState='error';const target=document.querySelector('[data-kvl-shell]');target.hidden=false;target.textContent='대회 정보를 불러오지 못했습니다. 주소를 확인해 주세요.';target.setAttribute('role','alert');
  let robots=document.querySelector('meta[name="robots"]');if(!robots){robots=document.createElement('meta');robots.name='robots';document.head.appendChild(robots);}robots.content='noindex,nofollow,noarchive';
 }finally{document.getElementById('kvlCompetitionLoading')?.remove();}
})();
