// Read-only gender routing; no cross-gender history or final outcome fallback.
export const historyGender = params => params.get('gender') === 'women' ? 'F' : 'M';
export const historyPath = gender => 'data/national/' + (gender === 'F' ? 'women' : 'men') + '-senior-history-v1.json';
export const genderText = gender => gender === 'F' ? '여자' : '남자';
export const genderQuery = gender => gender === 'F' ? '?gender=women' : '';
export function genderHref(url,gender){
 const u=new URL(url); if(gender==='F')u.searchParams.set('gender','women');else u.searchParams.delete('gender');
 for(const k of ['event','continental','worldcup','ranking'])u.searchParams.delete(k);
 u.hash='';return u.pathname+u.search;
}
export function projectCycleForGender(cycle,gender,db){
 if(gender!=='F')return cycle;
 const safe={...cycle,finalOutcome:null,korea:{country:'KOR',gender:'F',summary:['대한민국 여자대표팀','출전 경로 확인 중','공식 검증 자료 준비 중'],routeStatus:[],sourceIds:[]},relatedLinks:[],verificationNotes:[]};
 if(cycle.id!=='la2028'||cycle.rules.status!=='official_verified')return safe;
 const summary=db?.qualificationSummary, sourceMap=new Map((db?.sources||[]).map(s=>[s.id,s]));
 if(db?.scope?.gender!=='F'||summary?.gender!=='F'||summary?.cycleId!==cycle.id||!summary.sourceIds?.length||summary.sourceIds.some(id=>!sourceMap.has(id)))return safe;
 const replaceIds={'world-cup-field':'w-wc27-field','la28-field':'w-la28-field','asian-result':'w-avc-women-continental-2026-1'};
 const sources=cycle.sources.map(s=>{const x=sourceMap.get(replaceIds[s.id]);return x?{...s,title:x.title,url:x.url,checkedAt:x.verifiedAt}:s;});
 for(const id of summary.sourceIds){if(!sources.some(s=>s.id===id)){const x=sourceMap.get(id);sources.push({id,title:x.title,url:x.url,checkedAt:x.verifiedAt});}}
 return {...safe,korea:summary,sources,relatedLinks:summary.routeStatus.map(r=>({label:r.name,url:r.url})),verificationNotes:['2027 여자 월드컵 진출은 2026.10.05 공식 참가팀 발표 및 10.02 세계랭킹 기준.','LA28 출전권 자체는 미확보. 이후 공식 출전권 배분으로 갱신.']};
}
