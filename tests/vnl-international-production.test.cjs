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
test('men preserve the original competition data and the reviewed roster updates', () => {
 const file = 'data/competitions/vnl-men-2026/data.json';
 const snapshot = commit => JSON.parse(cp.execFileSync('git', ['show', commit + ':' + file], {encoding:'utf8', maxBuffer:5e6}));
 const {rosters, ...competition} = json(file);
 const original = snapshot('2791e93f730a13c7f64e209d802b7e1df43b4758');
 delete original.rosters;
 // Official match 26460 in Ottawa and match 26473 in Gliwice.
 const ottawa = original.matches.find(match => match.id === 'KVL-M-000027');
 Object.assign(ottawa, {time:'08:35', time_local:'19:35', localTimeLabel:'캐나다 현지 19:35 EDT'});
 original.matches.find(match => match.id === 'KVL-M-000040').score.sets[2].away = 15;
 original.standings.rows.find(row => row.team.code === 'ARG').pointRatio = '0.954';
 original.standings.rows.find(row => row.team.code === 'GER').pointRatio = '0.975';
 assert.deepEqual(competition, original);
 const reviewed = snapshot('be82c1b7fe262628a89005ca0d864a28b6498380');
 assert.deepEqual(rosters, reviewed.rosters);
});

test('official match corrections agree across calendar, match detail and standings', () => {
 const calendar = json('data/matches/vnl-2026-calendar.json').matches;
 const index = calendar.findIndex(row => row[0] === '2026-06-24' && row[3] === '아르헨티나' && row[4] === '독일');
 assert.equal(index, 39);
 const id = 'KVL-M-' + String(index + 1).padStart(6, '0');
 const compact = json('data/results/vnl-2026-set-scores.json').results.find(row => row[0] === id);
 const detailed = json('data/results/vnl-2026-men-set-scores.json').matches.find(row => row.match_id === id);
 assert.deepEqual(compact[3][2], [25, 15]);
 assert.deepEqual(detailed.sets[2], {home:25, away:15});
 assert.equal(calendar.find(row => row[0] === '2026-06-14' && row[3] === '튀르키예' && row[4] === '이탈리아')[1], '08:35');
 // This early fixture list used a different numbering system. Preserve its original bytes.
 const hash = require('node:crypto').createHash('sha256').update(fs.readFileSync('data/matches/vnl-2026-men.json')).digest('hex');
 assert.equal(hash, 'cfc9952cf3973e09273f9ab46271160bfec1dc36ce25009aa325ddd40d753a63');
 const table = json('data/standings/vnl-2026-men.json').rows;
 for (const [country, won, lost, ratio] of [['Argentina',1081,1133,0.954],['Germany',1133,1162,0.975]]) {
  const row = table.find(team => team.country === country);
  assert.deepEqual([row.points_won, row.points_lost, row.point_ratio], [won, lost, ratio]);
 }
});
