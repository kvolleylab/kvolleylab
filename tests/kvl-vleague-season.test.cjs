'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const api=require('../assets/js/kvl-vleague-season-v1.js');
const dataApi=require('../assets/js/kvl-competition-data-v2.js');
const manifest=()=>({schema_version:1,active:true,season:'2027-28',previous_season:'2026-27',starts_at:'2027-10-30T00:00:00+09:00',ends_at:'2028-04-30T00:00:00+09:00',approval_reference:'https://github.com/kvolleylab/kvolleylab/actions/runs/123456'});
test('season selection waits for start and retains completed season after the publisher window closes',()=>{
 const m=manifest();assert(api.validate(m));
 const start=Date.parse(m.starts_at),end=Date.parse(m.ends_at);
 assert.equal(api.select(m,start-1),'2026-27');assert.equal(api.select(m,start),'2027-28');
 assert.equal(api.select(m,end+1),'2027-28');
 const later={...m,season:'2030-31',previous_season:'2029-30',starts_at:'2030-10-01T00:00:00+09:00',ends_at:'2031-05-01T00:00:00+09:00'};
 assert.equal(api.select(later,Date.parse('2030-09-30T00:00:00Z')),'2029-30');
});
test('unapproved, malformed, off-origin, reversed and unrelated-year manifests cannot choose a new season',()=>{
 for(const change of [m=>m.active=false,m=>m.schema_version=2,m=>delete m.approval_reference,m=>m.approval_reference='https://example.com/pull/1',m=>m.season='2027-29',m=>m.season='../private',m=>m.previous_season='2028-29',m=>m.previous_season='',m=>m.starts_at='2027-10-30',m=>m.ends_at=m.starts_at,m=>m.ends_at='2030-01-01T00:00:00Z']){
  const m=manifest();change(m);assert(!api.validate(m));assert.equal(api.select(m,Date.parse('2028-01-01')),'2026-27');
 }
 assert.equal(api.select(null),'2026-27');
 assert.throws(()=>api.slug('2027-28','../women'));assert.throws(()=>api.slug('2027-29','men'));
 assert.equal(api.slug('2027-28','women'),'v-league-women-2027-28');
});
test('one same-origin manifest request per page and no credentials or redirect following',async()=>{
 let calls=0;
 const load=api.createLoader({now:()=>Date.parse('2027-11-01'),fetch:async(url,options)=>{
  calls++;assert.equal(url,api.MANIFEST_PATH);assert.equal(options.credentials,'omit');assert.equal(options.redirect,'error');assert.equal(options.cache,'no-store');
  return {ok:true,json:async()=>manifest()};
 }});
 assert.deepEqual(await Promise.all([load(),load(),load()]),['2027-28','2027-28','2027-28']);assert.equal(calls,1);
});
test('missing or rejected manifest keeps the existing season without any mutation',async()=>{
 for(const fetch of [async()=>({ok:false}),async()=>{throw Error('offline');},async()=>({ok:true,json:async()=>({active:true})})]){
  assert.equal(await api.createLoader({fetch})(),'2026-27');
 }
});
test('timeout bounds both transport and JSON decoding, including fetch implementations ignoring abort',async()=>{
 for(const fetch of [()=>new Promise(()=>{}),async()=>({ok:true,json:()=>new Promise(()=>{})})]){
  let callback,cleared=false;
  const load=api.createLoader({fetch,setTimeout:fn=>{callback=fn;return 1;},clearTimeout:id=>{assert.equal(id,1);cleared=true;}});
  const value=load();callback();assert.equal(await value,'2026-27');assert(cleared);
 }
});
test('new-season live wins and points require matching official season provenance and expire at 30 minutes',()=>{
 const now=Date.parse('2027-11-01T10:30:00Z'),key='024:001:FEMALE:2';
 const m={id:'VL2728-W-001',date:'2027-11-01',time:'19:00',status:'live',officialSourceKey:key,
  source:'https://user-api.kovo.co.kr/stat/game-schedule?seasonCode=024&gcode=001&leagueCode=201&gender=2&page=0&size=200',
  liveScore:{home:0,away:2,sourceKey:key,observedAt:'2027-11-01T10:20:00Z'},liveSets:[{home:23,away:25,status:'completed'},{home:21,away:25,status:'completed'}]};
 const state=dataApi.matchSummaryState(m,now);assert.equal(state.kind,'live');assert.equal(state.score.away,2);assert.equal(state.sets.length,2);
 for(const phase of ['204','202','203'])assert.equal(dataApi.matchSummaryState({...m,source:m.source.replace('leagueCode=201','leagueCode='+phase)},now).kind,'live');
 assert.equal(dataApi.matchSummaryState(m,now+20*60000).kind,'stale');
 for(const source of [m.source.replace('024','023'),m.source.replace('gender=2','gender=1'),m.source+'&seasonCode=024','https://user-api.kovo.co.kr/stat/game-schedule?gender=2','https://example.com/stat/game-schedule?seasonCode=024']){
  assert.equal(dataApi.matchSummaryState({...m,source},now).score,null);
 }
 const scheduled={...m,status:'scheduled',liveScore:undefined,liveSets:undefined};
 assert.equal(dataApi.matchSummaryState(scheduled,now).kind,'stale');
});
test('legacy redirect preserves explicit archive routes and builds only same-site current routes',async()=>{
 const html=fs.readFileSync(path.join(__dirname,'../v-league.html'),'utf8');
 const script=html.match(/<script>([\s\S]+?)<\/script>/)[1];
 for(const [query,expected] of [['?gender=women','v-league-women-2027-28'],['?competition=v-league-men-2026-27&view=schedule','v-league-men-2026-27'],['?competition=https://evil.example&division=women','v-league-women-2027-28']]){
  let result;
  const context={URLSearchParams,window:{KVLVLeagueSeasonV1:{load:async()=>'2027-28'}},location:{search:query,replace:url=>result=url}};
  await vm.runInNewContext(script,context);
  const url=new URL(result,'https://kvolleylab.com');assert.equal(url.origin,'https://kvolleylab.com');assert.equal(url.pathname,'/competition-engine.html');assert.equal(url.searchParams.get('competition'),expected);assert(!url.searchParams.has('gender'));
 }
});
test('home selects both new-season feeds and shortcuts without rewriting Cup or player routes',async()=>{
 const {JSDOM}=require(process.env.KVL_JSDOM_PATH||'jsdom');
 const root=path.join(__dirname,'..'),html=fs.readFileSync(path.join(root,'index.html'),'utf8');
 const dom=new JSDOM(html,{url:'https://kvolleylab.com/',runScripts:'outside-only',pretendToBeVisual:true}),w=dom.window,requests=[];
 try{
  w.Date.now=()=>Date.parse('2027-11-01T10:30:00Z');
  w.fetch=async url=>{
   requests.push(String(url));
   return {ok:true,json:async()=>String(url)===api.MANIFEST_PATH?manifest():{participants:[],matches:[]}};
  };
  w.eval(fs.readFileSync(path.join(root,'assets/js/kvl-competition-data-v2.js'),'utf8'));
  w.eval(fs.readFileSync(path.join(root,'assets/js/kvl-vleague-season-v1.js'),'utf8'));
  const ready=new Promise((resolve,reject)=>{
   const timer=setTimeout(()=>reject(Error('home did not finish season routing')),2000);
   const observer=new w.MutationObserver(()=>{if(w.document.querySelector('#home-matches').getAttribute('aria-busy')==='false'){clearTimeout(timer);observer.disconnect();resolve();}});
   observer.observe(w.document.querySelector('#home-matches'),{attributes:true});
  });
  for(const script of w.document.querySelectorAll('script:not([src]):not([type="application/ld+json"])'))w.eval(script.textContent);
  await ready;
  for(const gender of ['men','women'])assert(requests.some(url=>url.startsWith(`/data/competitions/v-league-${gender}-2027-28/data.json`)));
  assert(!requests.some(url=>url.includes('v-league-men-2026-27/data.json')));
  for(const link of w.document.querySelectorAll('.quick-tags a,.home-bar a'))if(link.textContent.includes('V-리그'))assert.equal(new URL(link.href).searchParams.get('competition'),'v-league-men-2027-28');
  assert(requests.some(url=>url.includes('kovo-cup-men-2026')));
  assert.equal(w.document.querySelector('a[href="/players.html"]'),null);
  assert([...w.document.querySelectorAll('template[data-admin-slot]')].some(t=>t.content.querySelector('a[href="/players.html"]')));
  w.document.querySelector('#genders [data-gender="women"]').click();
  assert(w.document.querySelector('#events a[href="/competition-engine.html?competition=v-league-women-2027-28"]'));
 }finally{w.close();}
});
