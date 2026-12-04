import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {createRequire} from 'node:module';
import {outputs,projectWorldCup} from '../scripts/build-world-cup-competition-v1.mjs';
import {worldCupTarget} from '../assets/js/world-cup-redirect-v1.mjs';
const require=createRequire(import.meta.url),{JSDOM}=require(process.env.KVL_JSDOM_PATH||'jsdom');
const contract=require('../assets/js/kvl-competition-config-v2.js');
const read=p=>fs.readFileSync(new URL('../'+p,import.meta.url),'utf8'),json=p=>JSON.parse(read(p));
function render(config,source){
 const url='https://kvolleylab.com/competition-engine.html?competition='+config.slug;
 const dom=new JSDOM('<body class="kvl1180-prototype kvl-competition-template-v2"><main data-kvl-shell></main></body>',{url,runScripts:'outside-only',pretendToBeVisual:true});
 const w=dom.window;w.matchMedia=()=>({matches:false});w.HTMLElement.prototype.scrollIntoView=()=>{};w.KVL_COMPETITION_PAGE_V2={deferRender:true};
 for(const name of ['data','shell','template','components'])w.eval(read('assets/js/kvl-competition-'+name+'-v2.js'));
 const data=contract.assemble(config,source,{slug:config.slug,canonical:url});assert.deepEqual([...w.KVLCompetitionDataV2.validate(data,{production:true})],[]);
 w.KVL_COMPETITION_V2_DATA=w.KVLCompetitionDataV2.normalize(data);w.KVLCompetitionShellV2.ensureShell();w.KVLCompetitionTemplateV2.apply();w.KVLCompetitionComponentsV2.render();
 for(const name of ['kvl-calendar-display-v1','kvl-match-calendar-v1','kvl-domestic-home-v2'])w.eval(read('assets/js/'+name+'.js'));
 w.KVLDomesticHomeV2.apply(w.KVL_COMPETITION_V2_DATA);return w;
}
for(const {config,data} of outputs()){
 test(config.slug+' preserves reviewed draw, unknown results and generated source parity',()=>{
  assert.deepEqual(json('data/competitions/'+config.slug+'/config.json'),config);assert.deepEqual(json('data/competitions/'+config.slug+'/data.json'),data);
  assert.equal(data.participants.length,32);assert.equal(data.standings.pools.length,8);assert.equal(data.matches.length,0);assert.deepEqual(data.rosters,{});assert.deepEqual(data.finalRanking,[]);
  assert(data.standings.pools.every(p=>p.rows.length===4&&p.rows.every(r=>r.rank===null&&r.points===null)));
  assert.equal(new Set(data.standings.pools.flatMap(p=>p.rows.map(r=>r.team.code))).size,32);
  const ops=json('data/competitions/'+config.slug+'/operations.json');assert.equal(ops.state,'DRAFT');assert.equal(ops.automation.enabled,false);
 });
 test(config.slug+' uses all six common tabs and renders pools, pending data and return route',()=>{
  const w=render(config,data);try{const d=w.document;
   assert.equal(d.querySelectorAll('.kvl1180-tabs a').length,6);assert.equal(d.querySelectorAll('.kvl1180-pool-card').length,8);assert.equal(d.querySelectorAll('.kvl1180-pool-row').length,32);assert.equal(d.querySelectorAll('.kvl1180-pool-venue').length,8);
   assert.equal(d.querySelectorAll('.kvl1180-combined-block').length,0);assert.equal(d.querySelectorAll('[data-match-id]').length,0);assert.equal(d.querySelectorAll('[data-roster-player]').length,0);
   const schedule=[...d.querySelectorAll('.dv2-metric')].find(e=>e.textContent.includes('전체 일정'));assert.match(schedule.textContent,/확인 전/);assert.doesNotMatch(schedule.textContent,/0경기/);assert.match(d.querySelector('[data-kvl-component="schedule-summary"]').textContent,/확인 전/);assert.doesNotMatch(d.querySelector('[data-kvl-component="schedule-summary"]').textContent,/0경기/);assert.equal(d.querySelector('.kvl1180-final-block').hidden,true);
   const expected=config.competition.gender==='men'?'G조 · 대한민국':'B조 · 대한민국';assert.match(d.querySelector('#groups').textContent,new RegExp(expected));
   assert.match(d.querySelector('#team-roster').textContent,/공식|확인/);
   assert.equal(d.querySelector('.dv2-hero-list').getAttribute('href'),config.structure.returnLink.url);
   assert(d.querySelector('[data-gender-link="women"]').href.includes('fivb-world-cup-2027-women'));
  }finally{w.close();}
 });
}
test('legacy addresses preserve gender and section, and never redirect off-site',()=>{
 for(const [hash,view] of Object.entries({'#wc-groups':'groups','#wc-teams':'rosters','#wc-sources':'resources','#wc-schedule':'schedule'})){
  const t=new URL(worldCupTarget('https://kvolleylab.com/fivb-world-cup-2027.html?gender=women'+hash));assert.equal(t.origin,'https://kvolleylab.com');assert.equal(t.searchParams.get('competition'),'fivb-world-cup-2027-women');assert.equal(t.searchParams.get('view'),view);
 }
 assert.equal(new URL(worldCupTarget('https://kvolleylab.com/fivb-world-cup-2027.html?view=https://evil.test&team=javascript:bad')).searchParams.get('team'),null);
 assert(worldCupTarget('https://kvolleylab.com/fivb-world-cup-2027.html#womenPanel').includes('women'));
});
test('future results and corrupt draw cannot silently regenerate public competition data',()=>{
 const source=json('data/national/fivb-world-cup-2027-v1.json'),cycle=json('data/olympics/la2028_v1.json'),continental=json('data/olympics/la2028-continentals-v1.json');
 source.events[0].pools[0].teams[0]='KOR';assert.throws(()=>projectWorldCup(source,cycle,continental,source.events[0]),/pools_invalid/);
});
test('existing VNL keeps its match metric, standings and return-link behavior',()=>{
 const config=json('data/competitions/vnl-men-2026/config.json'),data=json('data/competitions/vnl-men-2026/data.json'),w=render(config,data);try{
  assert.equal(w.document.querySelector('.dv2-hero-list'),null);assert.equal(w.document.querySelectorAll('.kvl1180-pool-venue').length,0);assert.match(w.document.querySelector('.dv2-metrics').textContent,/116/);assert.equal(w.document.querySelectorAll('.kvl1180-tabs a').length,6);
 }finally{w.close();}
});
test('existing university and KOVO Cup preserve their Hero navigation',()=>{
 for(const slug of ['university-goseong-women-2026','kovo-cup-men-2026']){
  const config=json('data/competitions/'+slug+'/config.json'),data=json('data/competitions/'+slug+'/data.json'),w=render(config,data);try{
   const link=w.document.querySelector('.dv2-hero-list');
   if(slug.startsWith('university-')){assert(link);assert.equal(link.getAttribute('href'),config.structure.hubUrl||'university-competitions.html');assert.equal(link.getAttribute('aria-label'),'대학배구 대회 목록');}
   else assert.equal(link,null);
  }finally{w.close();}
 }
});
