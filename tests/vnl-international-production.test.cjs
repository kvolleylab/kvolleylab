const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),cp=require('node:child_process');
const {JSDOM}=require(process.env.KVL_JSDOM_PATH||'jsdom'),C=require('../assets/js/kvl-competition-config-v2.js'),D=require('../assets/js/kvl-competition-data-v2.js');
const read=p=>fs.readFileSync(p,'utf8'),json=p=>JSON.parse(read(p));
function setup(gender){const slug=`vnl-${gender}-2026`,c=json(`data/competitions/${slug}/config.json`),s=json(`data/competitions/${slug}/data.json`),raw=C.assemble(c,s,{slug,canonical:`https://kvolleylab.com/competition-engine.html?competition=${slug}`});assert.deepEqual(D.validate(raw,{production:true}),[]);const w=new JSDOM('<body class="kvl1180-prototype kvl-competition-template-v2"><main data-kvl-shell></main></body>',{url:`https://kvolleylab.com/competition-engine.html?competition=${slug}`,runScripts:'outside-only',pretendToBeVisual:true}).window;w.matchMedia=()=>({matches:false});w.HTMLElement.prototype.scrollIntoView=()=>{};w.CSS={escape:s=>s};w.KVL_COMPETITION_PAGE_V2={deferRender:true};for(const n of ['data','shell','template','components'])w.eval(read(`assets/js/kvl-competition-${n}-v2.js`));const d=w.KVLCompetitionDataV2.normalize(raw);w.KVL_COMPETITION_V2_DATA=d;w.KVLCompetitionShellV2.ensureShell();w.KVLCompetitionTemplateV2.apply();w.KVLCompetitionComponentsV2.render();w.eval(read('assets/js/kvl-calendar-display-v1.js'));w.eval(read('assets/js/kvl-match-calendar-v1.js'));w.eval(read('assets/js/kvl-domestic-home-v2.js'));const hero=w.document.querySelector('.kvl1180-hero').innerHTML;w.KVLDomesticHomeV2.apply(d);return{w,d,hero,doc:w.document};}
for(const gender of ['men','women'])test(`${gender}: same six tabs, full meaning before calendar, original Hero, team records/calendar and roster`,()=>{const {w,d,doc,hero}=setup(gender);try{
 assert.equal(doc.body.dataset.kvlPresentation,'international-home-v2');assert.equal(doc.querySelector('.kvl1180-hero').innerHTML,hero);
 assert.equal(doc.querySelectorAll('.kvl1180-tabs a').length,6);assert.equal(doc.querySelector('.kvl1180-tabs [data-view=rosters]').textContent,'참가국·선수명단');
 const meaning=doc.querySelector('[data-kvl-section=qualifications]');for(const q of d.qualifications){assert.ok(meaning.textContent.includes(q.description));for(const n of q.resultTeams)assert.ok(meaning.textContent.includes(n));}
 assert.equal(doc.querySelector('.kvl1180-view[data-view=overview]').nextElementSibling,meaning);assert.ok(meaning.nextElementSibling.querySelector('[data-dv2-calendar]'));
 assert.equal(doc.querySelectorAll('.kvl1180-combined-row').length,18);assert.equal(doc.querySelectorAll('.kvl1180-combined-table-head>span').length,8);
 assert.ok(!doc.querySelector('.dv2-trophy.trophy-4'));assert.equal(doc.querySelector('[data-gender-link=women]').getAttribute('aria-disabled'),null);
 for(const view of ['schedule','groups','knockout','rosters','resources','overview']){doc.querySelector(`.kvl1180-tabs [data-view=${view}]`).click();assert.equal(new URL(w.location.href).searchParams.get('view'),view);assert.ok([...doc.querySelectorAll(`.kvl1180-view[data-view=${view}]`)].some(e=>!e.hidden));}
 const names=[...doc.querySelectorAll('.kvl1180-participant-button strong')].map(e=>e.textContent);assert.deepEqual(names,[...names].sort((a,b)=>a.localeCompare(b,'ko-KR')));
 w.history.pushState(null,'',`?competition=vnl-${gender}-2026&view=team&team=${gender==='men'?'POL':'TUR'}`);w.dispatchEvent(new w.PopStateEvent('popstate'));assert.equal(doc.querySelectorAll('[data-team-record]').length,5);assert.ok(doc.querySelector('[data-dv2-team-calendar]'));assert.equal(doc.querySelector('.dv2-team-match-list').open,true);
 assert.equal(doc.querySelector('[data-team-record=total] strong').textContent,'15경기');assert.ok(doc.querySelector('.dv2-team-calendar').textContent.includes(gender==='men'?'폴란드':'튀르키예'));
 }finally{w.close();}});
test('women: official source IDs, 108 preliminary / 8 final, results and independent rankings agree',()=>{const d=json('data/competitions/vnl-women-2026/data.json'),men=json('data/competitions/vnl-men-2026/data.json');assert.equal(d.matches.length,116);assert.equal(d.matches.filter(m=>m.stage==='예선').length,108);assert.equal(d.participants.length,18);assert.equal(Object.values(d.rosters).reduce((n,r)=>n+r.players.length,0),252);assert.equal(d.finalRankingFull.length,18);assert.equal(d.finalRanking[0].code,'TUR');const ids=new Set(men.matches.map(m=>m.id));assert.ok(d.matches.every(m=>!ids.has(m.id)&&m.sourceUrl&&m.sourceId));for(const r of d.standings.rows){const games=d.matches.filter(m=>m.stage==='예선'&&[m.home.code,m.away.code].includes(r.team.code));assert.equal(games.length,r.played);assert.equal(games.filter(m=>m.score[m.home.code===r.team.code?'home':'away']===3).length,r.wins);}assert.ok(Object.values(d.rosters).every(r=>r.players.every(p=>!p.playerId&&p.officialProfileUrl)));});
test('men VNL keeps the reviewed bytes and original roster IDs across the Volleybox update',()=>{
 const file='data/competitions/vnl-men-2026/data.json';
 const approved=json('scripts/quality_audit/public-review-manifest.json').files[file];
 assert.equal(approved.record_status,'VERIFIED');
 assert.equal(require('node:crypto').createHash('sha256').update(read(file)).digest('hex'),approved.sha256);
 const original=JSON.parse(cp.execFileSync('git',['show','2791e93f730a13c7f64e209d802b7e1df43b4758:'+file],{encoding:'utf8',maxBuffer:5e6}));
 const current=json(file);
 let changed=0;
 for(const [code,team] of Object.entries(current.rosters)){
  team.players.forEach((p,i)=>{
   const before=original.rosters[code].players[i];
   if(p.volleybox===before.volleybox)return;
   assert.notEqual(p.volleyboxLinkType,before.volleyboxLinkType);
   p.volleybox=before.volleybox;
   p.volleyboxLinkType=before.volleyboxLinkType;
   changed++;
  });
 }
 assert.equal(changed,233);
 assert.deepEqual(current,original);
});
