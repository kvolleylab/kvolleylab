import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {createRequire} from 'node:module';
import {CATEGORIES,groupByYear,selectYear,selectItems,hubUrl} from '../assets/js/international-hub-model-v1.js';
const require=createRequire(import.meta.url),{JSDOM}=require(process.env.KVL_JSDOM_PATH||'jsdom');
const root=fileURLToPath(new URL('../',import.meta.url)),read=p=>fs.readFileSync(path.join(root,p),'utf8'),json=p=>JSON.parse(read(p));
const data=json('data/international/senior-competitions.json'),today='2026-12-05';

test('registered World Cup cards link both reviewed common pages and preserve source dates',()=>{
 const events=json('data/national/fivb-world-cup-2027-v1.json').events;
 for(const event of events){
  const card=data.competitions.find(x=>x.id===event.id);assert(card);
  assert.equal(card.family,'world-championship');assert.equal(card.gender,event.gender);
  assert.equal(card.href,'competition-engine.html?competition='+event.id);
  assert.equal(card.startDate,event.startDate);assert.equal(card.endDate,event.endDate);
  assert.equal(card.hero.config,'data/competitions/'+event.id+'/config.json');assert(fs.existsSync(path.join(root,card.hero.config)));
 }
 assert.equal(new Set(data.competitions.map(x=>x.id)).size,data.competitions.length);
 for(const id of ['asian-games-men-2026','asian-games-women-2026','avc-men-continental-2026','avc-women-continental-2026','vnl-men-2026'])assert(data.competitions.some(x=>x.id===id));
});
test('each category contains only registered years and its own competition counts',()=>{
 assert.deepEqual(groupByYear(data,{category:'world-championship',today}).map(x=>[x.year,x.count]),[[2027,2]]);
 assert.deepEqual(groupByYear(data,{category:'olympic',today}).map(x=>[x.year,x.count]),[[2032,1],[2028,1]]);
 assert.deepEqual(groupByYear(data,{category:'continental',today}).map(x=>[x.year,x.count]),[[2026,2]]);
 for(const [category] of CATEGORIES){for(const g of groupByYear(data,{category,today})){assert(g.count>0);assert.equal(g.items.length,g.count);}}
 assert.deepEqual(groupByYear(data,{category:'multi-sport',today}),[]);assert.deepEqual(groupByYear(data,{category:'invalid',today}),[]);
});
test('default or obsolete year chooses current, nearest upcoming or latest archived edition',()=>{
 assert.equal(selectYear(data,{today}),2026);assert.equal(selectYear(data,{category:'world-championship',requestedYear:2026,today}),2027);
 assert.equal(selectYear(data,{category:'olympic',today}),2028);assert.equal(selectYear(data,{category:'olympic',requestedYear:2032,today}),2032);
 assert.equal(selectYear(data,{category:'olympic',today:'2030-01-01'}),2032);assert.equal(selectYear(data,{category:'olympic',today:'2033-01-01'}),2032);
 assert.equal(selectYear(data,{category:'multi-sport',today}),undefined);
});
test('Olympic cards reuse registered cycles without claiming tournament fixtures or rules',()=>{
 for(const cycle of json('data/olympics/cycles_v1.json').cycles){
  const item=data.competitions.find(x=>x.id===cycle.id);assert(item);assert.equal(item.year,cycle.year);assert.equal(item.gender,'all');
  assert.equal(item.href,'olympic-roadmap.html?cycle='+cycle.id);assert.equal(item.showInRecent,false);
  assert.equal(item.startDate,undefined);assert.equal(item.endDate,undefined);assert.match(item.card.dateLabel,/배구 세부 일정 확인 전/);
 }
});
test('home keeps the existing recent three and never promotes future World Cups',()=>{
 assert.deepEqual(selectItems(data,{year:2026,today}).map(x=>x.id),['asian-games-men-2026','asian-games-women-2026','avc-men-continental-2026']);
 assert.deepEqual(selectItems(data,{year:2027,today}),[]);
 assert.equal(selectItems(data,{year:2027,category:'world-championship',today}).length,2);
 assert.equal(hubUrl('/hub',{year:2027,category:'world-championship',all:true}),'/hub?year=2027&view=all&category=world-championship');
});
async function open(query=''){
 const dom=new JSDOM(read('international-competition-senior-national-team.html'),{url:'https://kvolleylab.com/international-competition-senior-national-team.html'+query,runScripts:'outside-only',pretendToBeVisual:true});
 const w=dom.window,RealDate=w.Date;w.Date=class extends RealDate{constructor(...args){super(...(args.length?args:['2026-12-04T15:00:00Z']));}static now(){return Date.parse('2026-12-04T15:00:00Z');}};
 w.fetch=async input=>{const u=new URL(input,w.location.href);assert.equal(u.origin,w.location.origin);const p=path.join(root,u.pathname);return {ok:fs.existsSync(p),status:fs.existsSync(p)?200:404,json:async()=>JSON.parse(fs.readFileSync(p,'utf8')),text:async()=>fs.readFileSync(p,'utf8')};};
 const files=['international-hub-model-v1','international-hub-cards-v1','international-hub-icons-v1','international-hub-years-v1'];
 w.eval(files.map(f=>read('assets/js/'+f+'.js').replace(/^import .*;\s*$/gm,'').replace(/^export\s*\{[^}]*\};\s*$/gm,'').replace(/\bexport (?=(const|function))/g,'')).join('\n'));
 for(let n=0;n<100&&w.document.querySelector('#hubContent').dataset.ready!=='true';n++)await new Promise(r=>setTimeout(r,5));
 assert.equal(w.document.querySelector('#hubContent').dataset.ready,'true');return w;
}
for(const query of ['?category=world-championship','?category=world-championship&year=2026','?category=world-championship&year=2026&view=all'])test('World Cup navigation renders useful 2027 links: '+query,async()=>{
 const w=await open(query);try{
  const d=w.document;assert.equal(d.querySelectorAll('.hub-shortcut').length,6);assert.equal(d.querySelectorAll('.senior-recent-card').length,2);
  for(const gender of ['men','women'])assert(d.querySelector(`a[href="competition-engine.html?competition=fivb-world-cup-2027-${gender}"]`));
  assert(!d.querySelector('[data-year="2026"]'));assert(!d.querySelector('[role="alert"]'));
  if(query.includes('year=2026'))assert.equal(new URL(w.location.href).searchParams.get('year'),'2027');
  if(!query.includes('view=all'))assert.equal(d.querySelector('[data-year="2027"] button').getAttribute('aria-expanded'),'true');
 }finally{w.close();}
});
test('Olympic category expands LA28 and supports the 2032 accordion with no empty years',async()=>{
 const w=await open('?category=olympic');try{const d=w.document;
  assert.deepEqual([...d.querySelectorAll('.hub-year')].map(x=>x.dataset.year),['2032','2028']);
  assert.equal(d.querySelector('[data-year="2028"] button').getAttribute('aria-expanded'),'true');assert(d.querySelector('a[href="olympic-roadmap.html?cycle=la2028"]'));
  const button=d.querySelector('[data-year="2032"] button');button.click();await new Promise(r=>setTimeout(r,0));
  assert.equal(button.getAttribute('aria-expanded'),'true');assert(d.querySelector('a[href="olympic-roadmap.html?cycle=brisbane2032"]'));assert.match(d.querySelector('[data-competition="brisbane2032"]').textContent,/남녀/);
 }finally{w.close();}
});
test('empty categories render a clear message without phantom years or loading error',async()=>{
 for(const query of ['?category=multi-sport','?category=unknown&year=2026&view=all']){const w=await open(query);try{const d=w.document;assert.equal(d.querySelectorAll('.hub-year').length,0);assert(d.querySelector('.hub-empty'));assert.equal(d.querySelector('[role="alert"]'),null);}finally{w.close();}}
});
test('home shortcuts select the right editions while the current recent section stays open',async()=>{
 const w=await open();try{const d=w.document;
  assert(d.querySelector('.hub-shortcut[href$="year=2027&category=world-championship"]'));assert(d.querySelector('.hub-shortcut[href$="year=2028&category=olympic"]'));
  assert.equal(d.querySelector('[data-year="2026"] button').getAttribute('aria-expanded'),'true');assert.equal(d.querySelectorAll('#year-2026 .senior-recent-card').length,3);
  assert.equal(d.querySelectorAll('[data-year="2025"],[data-year="2024"],[data-year="2023"],[data-year="2022"]').length,0);
 }finally{w.close();}
});
