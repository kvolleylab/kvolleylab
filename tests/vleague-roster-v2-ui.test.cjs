'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {JSDOM}=require(process.env.KVL_JSDOM_PATH||'jsdom');
const root=path.resolve(__dirname,'..'),read=p=>fs.readFileSync(path.join(root,p),'utf8'),json=p=>JSON.parse(read(p));
const view=require('../assets/js/kvl-vleague-roster-v2.js');
const bridgeApi=require('../assets/js/kvl-vleague-draft-bridge-v1.js');
const config=require('../assets/js/kvl-competition-config-v2.js'),mods=require('../assets/js/kvl-competition-modules-v2.js');
const source=json('data/kovo/official-notices/2026-27/draft_registration_bridge.json');
const schools=json('data/draft-applicants/2026-27/education-v1.json');
const bridge=bridgeApi.withEducation(source,schools);
function load(g){
 const dir='data/competitions/v-league-'+g+'-2026-27/',c=json(dir+'config.json');
 const d=mods.apply(config.assemble(c,json(dir+c.data),{slug:'v-league-'+g+'-2026-27',canonical:'https://kvolleylab.com/competition-engine.html'}),c.modules||[],(c.modules||[]).map(m=>json(dir+m.source)));
 return bridgeApi.reconcileCurrent(d,bridge);
}
const men=load('men'),women=load('women');
function mount(d,teamCode){
 const dom=new JSDOM('<main id="target"></main>',{url:'https://kvolleylab.com/competition-engine.html?competition=v-league-men-2026-27&view=rosters'});
 const host=dom.window.document.getElementById('target');
 const t=d.participants.find(t=>t.code===teamCode);
 global.window=dom.window;
 global.window.KVLPlayerIdCollisionV1=require('../assets/js/player-id-collision-quarantine-v1.js');
 assert.equal(view.render(host,d,t,d.rosters[teamCode].players),true);
 return {dom,host};
}
test('native v2 roster displays official current club count and initial athlete',()=>{
 const {dom,host}=mount(men,'OKF');
 try{
  assert.match(host.textContent,/OK저축은행 선수명단/);
  assert.match(host.textContent,/공식 등록 공시 기준/);
  assert.equal(host.querySelectorAll('[data-choice]').length,men.rosters.OKF.players.length);
  assert.ok(host.querySelector('.kvlrv2-profile-link'));
 }finally{dom.window.close();delete global.window}
});
test('name links navigate directly while row selection and keyboard stay usable',()=>{
 const {dom,host}=mount(men,'OKF');
 try{
  const row=[...host.querySelectorAll('[data-choice]')].find(x=>x.textContent.includes('윤경'));
  assert.ok(row);
  assert.equal(row.getAttribute('role'),'option');
  assert.equal(row.getAttribute('tabindex'),'0');
  const nameLink=row.querySelector('.kvlrv2-name-link');
  assert.ok(nameLink);
  assert.equal(new URL(nameLink.href).searchParams.get('id'),'KVL-P-000008');
  assert.match(nameLink.getAttribute('aria-label'),/윤경 선수 프로필/);
  const other=[...host.querySelectorAll('[data-choice]')].find(x=>x.textContent.includes('김정호'));
  assert.ok(other);
  other.dispatchEvent(new dom.window.KeyboardEvent('keydown',{key:'Enter',bubbles:true}));
  assert.match(host.querySelector('[data-detail]').textContent,/김정호/);
 }finally{dom.window.close();delete global.window}
 const {dom:wdom,host:whost}=mount(women,'RSP');
 try{
  const row=[...whost.querySelectorAll('[data-choice]')].find(x=>x.textContent.includes('김아중'));
  assert.ok(row);
  assert.equal(row.querySelector('.kvlrv2-name-link'),null,'unverified ID has no profile link');
 }finally{wdom.window.close();delete global.window}
});

test('all fourteen teams retain source counts, newcomer links and evidenced schools',()=>{
 for(const [gender,d] of [['M',men],['W',women]]){
  assert.equal(d.participants.length,7);
  for(const t of d.participants){
   const {dom,host}=mount(d,t.code);
   try{
    assert.equal(host.querySelectorAll('.kvlrv2-row').length,d.rosters[t.code].players.length,t.name);
    assert.ok(host.textContent.includes(t.name),t.name);
    for(const r of bridge.registered.filter(x=>x.gender===gender&&x.team_code===t.code)){
     const row=[...host.querySelectorAll('.kvlrv2-row')].find(el=>
      el.querySelector('.kvlrv2-name strong')?.textContent===r.name&&
      Number(el.querySelector('.kvlrv2-number')?.textContent)===r.number);
     assert.ok(row,t.name+' / '+r.name);
     row.click();
     const link=row.querySelector('.kvlrv2-name-link'),detail=host.querySelector('[data-detail]');
     if(r.player_id){
      assert.ok(link,t.name+' / '+r.name+' should have name link');
      assert.equal(new URL(link.href).searchParams.get('id'),r.player_id);
      assert.ok(detail.querySelector('.kvlrv2-profile-link'));
     }else{
      assert.equal(link,null,t.name+' / '+r.name+' must have no invented profile link');
      assert.equal(detail.querySelector('.kvlrv2-profile-link'),null);
     }
     for(const [field,expected] of Object.entries(r.education||{})){
      if(['high_school','university'].includes(field))assert.ok(detail.textContent.includes(expected),r.name+' / '+field);
     }
    }
   }finally{dom.window.close();delete global.window}
  }
 }
});
test('verified rookie shows high school + university and a safe canonical link',()=>{
 const {dom,host}=mount(men,'OKF');
 try{
  const yoon=[...host.querySelectorAll('[data-choice]')].find(x=>x.textContent.includes('윤경'));
  assert.ok(yoon);yoon.click();
  const y=host.querySelector('[data-detail]');
  assert.match(y.textContent,/윤경/);
  assert.match(y.textContent,/남성고/);
  assert.match(y.textContent,/인하대/);
  assert.match(y.querySelector('.kvlrv2-profile-link').href,/id=KVL-P-000008/);
  assert.ok(!y.textContent.includes('KVL-P-000008'));
 }finally{dom.window.close();delete global.window}
});
test('verified high school-only draft never invents a university or profile ID',()=>{
 const {dom,host}=mount(women,'RSP');
 try{
  const item=[...host.querySelectorAll('[data-choice]')].find(x=>x.textContent.includes('김아중'));
  assert.ok(item);item.click();
  const y=host.querySelector('[data-detail]');
  assert.match(y.textContent,/청수고/);
  assert.equal(y.querySelectorAll('.kvlrv2-school-grid>div').length,1);
  assert.doesNotMatch(y.textContent,/대학교/);
  assert.equal(y.querySelector('.kvlrv2-profile-link'),null);
 }finally{dom.window.close();delete global.window}
});
test('filters and roster selection keep current list; non-V-League is untouched',()=>{
 const {dom,host}=mount(men,'KEP');
 try{
  assert.ok(host.querySelectorAll('[data-choice]').length>10);
  const btn=host.querySelector('[data-filter="rookie"]');
  assert.ok(btn);btn.click();
  const filtered=host.querySelectorAll('[data-choice]').length;
  assert.ok(filtered>0&&filtered<men.rosters.KEP.players.length);
  const input=host.querySelector('[data-roster-search]');
  input.value='이율리';input.dispatchEvent(new dom.window.Event('input',{bubbles:true}));
  assert.equal(host.querySelectorAll('[data-choice]').length,1);
  assert.equal(host.querySelector('.kvlrv2-schools'),null);
  assert.equal(host.querySelector('.kvlrv2-profile-link'),null);
  assert.equal(view.render(host,{competitionId:'OTHER'},null,[]),false);
 }finally{dom.window.close();delete global.window}
});
test('existing linked veteran uses explicit pro scope to avoid national-ID collision',()=>{
 const legacy=structuredClone(men);
 const veteran=legacy.rosters.KAL.players.find(p=>p.name==='김규민');
 assert.equal(veteran.playerId,'KVL-P-001817');
 assert.equal(veteran.legacyPlayerId,'KVL-P-001620');
 // Retain the original collision regression against the approved prior ID.
 veteran.playerId=veteran.legacyPlayerId;
 delete veteran.legacyPlayerId;
 const {dom,host}=mount(legacy,'KAL');
 try{
  const player=[...host.querySelectorAll('[data-choice]')].find(x=>x.textContent.includes('김규민'));
  assert.ok(player);player.click();
  const href=host.querySelector('.kvlrv2-profile-link').href;
  assert.equal(new URL(href).searchParams.get('id'),'KVL-P-001620');
  assert.match(href,/scope=pro/);
  assert.equal(host.querySelector('.kvlrv2-schools'),null);
 }finally{dom.window.close();delete global.window}
});
test('all 32 corrected veterans link to distinct canonical IDs without legacy scope',()=>{
 const corrections=json('config/quality-audit/player-corrections-v2.json').id_corrections;
 assert.equal(corrections.length,32);
 for(const correction of corrections){
  const team=Object.entries(men.rosters).find(([,roster])=>roster.players.some(p=>p.playerId===correction.new_id));
  assert.ok(team,correction.new_id);
  const [teamCode,roster]=team;
  const source=roster.players.find(p=>p.playerId===correction.new_id);
  assert.equal(source.legacyPlayerId,correction.old_id);
  const {dom,host}=mount(men,teamCode);
  try{
   const row=[...host.querySelectorAll('[data-choice]')].find(el=>el.querySelector('.kvlrv2-name strong')?.textContent===source.name);
   assert.ok(row,source.name);row.click();
   for(const link of [row.querySelector('.kvlrv2-name-link'),host.querySelector('.kvlrv2-profile-link')]){
    assert.ok(link,source.name);
    const url=new URL(link.href);
    assert.equal(url.searchParams.get('id'),correction.new_id);
    assert.equal(url.searchParams.has('scope'),false);
   }
  }finally{dom.window.close();delete global.window}
 }
});
test('team page keeps existing match, main navigation and private user-account controls',()=>{
 const engine=read('competition-engine.html'),player=read('player.html'),search=read('players.html');
 assert.match(engine,/kvl-vleague-roster-v2/);
 assert.match(engine,/kvl-vleague-draft-bridge-v1/);
 assert.match(player,/admin-player-profile-notes-v1/);
 assert.match(search,/player-workspace-v1/);
 assert.match(engine,/kvl-vleague-matrix-core-v1/);
});

test('KOVO notices preserve registration counts and display DOB is bound to the registration',()=>{
 const reviews=json('data/team-rosters/v-league/kovo-profile-reviews-2026-27.json');
 const d={...men,kovoReviews:reviews};
 const airline=mount(d,'KAL');
 try{
  assert.match(airline.host.querySelector('.kvlrv2-status').textContent,/최원빈 · 해외 임대/);
  assert.equal(airline.host.querySelectorAll('[data-choice]').length,men.rosters.KAL.players.length);
 }finally{airline.dom.window.close();delete global.window}
 const park=men.rosters.WRC.players.find(p=>p.name==='박상우');
 for(const [source,expected] of [[park.registrationSource,true],['',false]]){
  const input={...d,rosters:{...d.rosters,WRC:{...d.rosters.WRC,players:[{...park,registrationSource:source}]}}};
  const {dom,host}=mount(input,'WRC');
  try{
   assert.equal(Boolean(host.querySelector('[data-detail] .kvlrv2-kovo-source')),expected);
   assert.equal(host.querySelector('[data-detail]').textContent.includes('2003-08-08'),expected);
   assert.equal(input.rosters.WRC.players[0].dob,park.dob);
  }finally{dom.window.close();delete global.window}
 }
});

test('Free agency stays with the reviewed season row and is cleared on a later registration',()=>{
 const reviews=json('data/team-rosters/v-league/kovo-profile-reviews-2026-27.json');
 for(const notice of reviews.freeAgencyNotices){
  const code=notice.team, team=men.rosters[code];
  for(const later of [false,true]){
   const players=team.players.map(p=>later?{...p,lastChangeSource:'https://kovo.co.kr/news/official-notices/160999'}:{...p});
   const input={...men,kovoReviews:reviews,rosters:{...men.rosters,[code]:{...team,players}}};
   const {dom,host}=mount(input,code);
   try{
    const rows=Array.from(host.querySelectorAll('[data-choice]'));
    assert.equal(rows.length,team.players.length);
    assert.equal(rows.filter(el=>el.textContent.includes('자유신분 공시')).length,later?0:notice.players.length);
    for(const person of notice.players){
     const row=rows.find(el=>el.dataset.choice.endsWith('/'+person.name));
     host.querySelector('[data-choice="'+row.dataset.choice+'"]').dispatchEvent(new dom.window.KeyboardEvent('keydown',{key:'Enter',bubbles:true}));
     const link=host.querySelector('.kvlrv2-release a');
     assert.equal(link?.href,later?undefined:'https://kovo.co.kr/news/official-notices/'+notice.noticeId);
    }
   }finally{dom.window.close();delete global.window}
  }
 }
});
