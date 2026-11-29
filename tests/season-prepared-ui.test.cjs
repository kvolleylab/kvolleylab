'use strict';
// Synthetic new-season fixtures exercise actual page templates. These checks
// do not represent next-season source observations, browser pixels or deployment.
const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
const {JSDOM}=require(process.env.KVL_JSDOM_PATH||'jsdom');
const root=path.resolve(__dirname,'..');
const sandbox=execFileSync('python3',['-c',[
 'import sys,tempfile',
 'from pathlib import Path',
 "sys.path[:0]=['scripts','tests']",
 'from test_kvl_season_prepare import previous_repository, observed',
 'from kvl_season_prepare import prepare, write_proposal',
 "root=Path(tempfile.mkdtemp(prefix='kvl-prepared-page-test-'))",
 'previous_repository(root)',
 "result=prepare(root,observed(),previous='2026-27')",
 "write_proposal(root,result,root/'data/automation/season-proposals/2027-28')",
 'print(root)'
].join('\n')],{cwd:root,encoding:'utf8'}).trim();
test.after(()=>fs.rmSync(sandbox,{recursive:true,force:true}));
const proposal=path.join(sandbox,'data/automation/season-proposals/2027-28/candidate');
const source={},configs={};
for(const gender of ['men','women']){
 const base=path.join(proposal,`data/competitions/v-league-${gender}-2027-28`);
 source[gender]=JSON.parse(fs.readFileSync(path.join(base,'data.json'),'utf8'));
 configs[gender]=JSON.parse(fs.readFileSync(path.join(base,'config.json'),'utf8'));
 test(`${gender}: generated page passes the unchanged production config/data scaffold gate`,()=>{
  const output=execFileSync('node',['scripts/scaffold-competition-v2.cjs','--check',base],{cwd:root,encoding:'utf8'});
  assert.match(output,/PASS config\/data\/modules/);
  assert.equal(configs[gender].structure.roster.mode,'none');assert.deepEqual(configs[gender].modules,[]);
  assert.equal(configs[gender].structure.knockout.periods,undefined);
  assert.equal(configs[gender].structure.knockout.periodSource,undefined);
  assert.deepEqual(configs[gender].structure.calendarDisplay.events,[]);
 });
}
for(const gender of ['men','women'])for(const width of [1440,390,360])test(`${gender}: synthetic prepared page preserves layout structure, schedule and empty roster at ${width}px`,async()=>{
 const dom=new JSDOM('<body class="kvl1180-prototype kvl-competition-template-v2"><main data-kvl-shell></main></body>',{
  url:`https://kvolleylab.com/competition-engine.html?competition=v-league-${gender}-2027-28&view=overview`,runScripts:'outside-only',pretendToBeVisual:true});
 const w=dom.window,errors=[],requests=[];
 try{
  Object.defineProperty(w,'innerWidth',{value:width,configurable:true});
  Object.defineProperty(w.document.documentElement,'clientWidth',{value:width,configurable:true});
  w.Date.now=()=>Date.parse(source[gender].matches[0].date+'T00:00:00+09:00');
  w.matchMedia=query=>({matches:/max-width\s*:\s*(\d+)px/.test(query)?width<=Number(query.match(/max-width\s*:\s*(\d+)px/)[1]):false,media:query,addListener(){},removeListener(){}});
  w.CSS={escape:s=>String(s).replace(/[^a-zA-Z0-9_-]/g,c=>'\\'+c)};
  w.HTMLElement.prototype.scrollIntoView=()=>{};
  w.addEventListener('error',event=>errors.push(event.error?.message||String(event.error)));
  w.KVL_COMPETITION_PAGE_V2={deferRender:true,production:true,collectionRoot:'/data/competitions/'};
  w.fetch=async input=>{
   const url=new URL(input,w.location.href),m=url.pathname.match(/^\/data\/competitions\/v-league-(men|women)-2027-28\/(config|data)\.json$/);
   assert.equal(url.origin,'https://kvolleylab.com');assert(m,`unexpected request ${url.pathname}`);requests.push(url.pathname);
   return {ok:true,json:async()=>structuredClone(m[2]==='config'?configs[m[1]]:source[m[1]])};
  };
  for(const name of ['config','data','shell','template','components'])w.eval(fs.readFileSync(path.join(root,`assets/js/kvl-competition-${name}-v2.js`),'utf8'));
  const slug=`v-league-${gender}-2027-28`;
  const d=w.KVLCompetitionDataV2.normalize(w.KVLCompetitionConfigV2.assemble(configs[gender],source[gender],{slug,canonical:w.location.href}));
  w.KVL_COMPETITION_V2_DATA=d;
  w.KVLCompetitionShellV2.ensureShell();w.KVLCompetitionTemplateV2.apply();w.KVLCompetitionComponentsV2.render();
  for(const file of ['kvl-calendar-display-v1.js','kvl-match-calendar-v1.js','kvl-domestic-home-v2.js'])w.eval(fs.readFileSync(path.join(root,'assets/js',file),'utf8'));
  w.KVLDomesticHomeV2.apply(d);await w.KVLDomesticHomeV2.matchesReady;
  const doc=w.document;
  assert.equal(doc.querySelectorAll('.kvl1180-match-row').length,126);
  assert.equal(doc.querySelectorAll('.dv2-team-tile').length,7);
  assert.equal(doc.querySelectorAll('[data-roster-player]').length,0);
  assert.equal(doc.querySelectorAll('.dv2-team-order-note').length,0);
  for(const division of ['men','women']){
   const card=doc.querySelector(`[data-summary-gender="${division}"]`);assert(card);assert(!card.querySelector('.dv2-summary-error'));
   assert.equal(card.querySelector('[data-kind="recent"] .dv2-summary-game'),null);
   const next=card.querySelector('[data-kind="next"] .dv2-summary-game');assert(next);
   assert.equal(new URL(next.href).searchParams.get('competition'),`v-league-${division}-2027-28`);
   assert.equal(next.querySelector('.dv2-summary-score').textContent,'VS');
  }
  assert(!doc.body.textContent.includes('2026-27'),'previous-season labels must not leak into the new page');
  assert.deepEqual(errors,[]);
  assert(requests.every(url=>url.includes('2027-28')));
 }finally{w.close();}
});
