'use strict';
const assert=require('node:assert/strict');
const {test}=require('node:test');
const {spawnSync,spawn}=require('node:child_process');
const fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const vm=require('node:vm');
const entry=path.resolve(__dirname,'../scripts/quality_audit/ui.cjs');
const {selection,manifest,inspectRoster}=require(entry);
const widths=[1180,390,360];
const slugs=['kovo-cup-men-2026','kovo-cup-women-2026','v-league-men-2026-27','v-league-women-2026-27'];
const views=['overview','schedule','groups','knockout','rosters','resources'];
const oldIDs=widths.flatMap(width=>slugs.flatMap(slug=>views.map(view=>`ui:${slug}:${view}:${width}`)));
const cli=(args=[],env={})=>spawnSync(process.execPath,[entry,'.',...args],{encoding:'utf8',timeout:10000,env:{...process.env,...env}});
const rows=run=>run.stdout.trim().split('\n').filter(Boolean).map(line=>JSON.parse(line));

test('dependency-free inventory exactly preserves the 72 legacy IDs and order',()=>{
 const run=cli(['--list'],{KVL_PLAYWRIGHT_PATH:'/missing/required-browser'});
 assert.equal(run.status,0);
 assert.deepEqual(JSON.parse(run.stdout).map(row=>row.id),oldIDs);
});

test('six four-target shards per viewport partition the legacy inventory without duplicates',()=>{
 const all=[];
 for(const width of widths)for(let start=0;start<24;start+=4){
  const part=manifest(selection(['--viewport',String(width),'--start',String(start),'--count','4']));
  assert.equal(part.length,4);
  assert.deepEqual(part.map(row=>row.target_index),[start,start+1,start+2,start+3]);
  all.push(...part.map(row=>row.id));
 }
 assert.deepEqual(all,oldIDs);
 assert.equal(new Set(all).size,72);
});

test('invalid, empty, oversized and duplicate shard selections fail closed',()=>{
 for(const args of [
  ['--viewport','1440'],['--count','0'],['--start','24'],['--start','-1'],
  ['--start','23','--count','2'],['--count','1.5'],['--count'],
  ['--start','0','--start','1'],['--unknown'],['--count','9007199254740992']
 ]){
  const run=cli([...args,'--list']);
  assert.equal(run.status,2,JSON.stringify(args));
  assert.equal(rows(run)[0].outcome,'NOT VERIFIED');
 }
});

function mockBrowser(t,mode){
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'kvl-audit-ui-shard-'));
 t.after(()=>fs.rmSync(dir,{recursive:true,force:true}));
 const mock=path.join(dir,'browser.cjs');
 fs.writeFileSync(mock,`
 let evaluateCount=0;
 const page={setDefaultTimeout(){},on(){},async goto(){${mode==='navigation-error'?'throw new Error("private-fixture-sentinel");':''}},async waitForFunction(){},async evaluate(){
  evaluateCount++;
  if(evaluateCount%3===1)return false;
  if(evaluateCount%3===2)return true;
  return {overflow:${mode==='assertion-fail'},logos:0,align:false,clipping:false,gender:'men',accent:'#292d33',activeView:'overview',tabs:6};
 }};
 module.exports={chromium:{async launch(){${mode==='launch-error'?'throw new Error("private-fixture-sentinel");':''}
  return {async newContext(){return {async route(){},async newPage(){return page;},async close(){}};},
   async close(){${mode==='hang-after-result'?'await new Promise(()=>setInterval(()=>{},1000));':''}}};
 }}};
 `);
 return mock;
}

test('successful shard emits only its requested ID and timing evidence',t=>{
 const run=cli(['--viewport','1180','--count','1'],{KVL_PLAYWRIGHT_PATH:mockBrowser(t,'pass')});
 assert.equal(run.status,0);
 const result=rows(run);
 assert.equal(result.length,1);
 assert.equal(result[0].id,oldIDs[0]);
 assert.equal(result[0].outcome,'PASS');
 assert.ok(Number.isFinite(result[0].duration_seconds));
 assert.ok(Date.parse(result[0].finished_at)>=Date.parse(result[0].started_at));
});

test('assertion failure returns failure exit and original FAIL classification',t=>{
 const run=cli(['--viewport','1180','--count','1'],{KVL_PLAYWRIGHT_PATH:mockBrowser(t,'assertion-fail')});
 assert.equal(run.status,1);
 assert.equal(rows(run)[0].outcome,'FAIL');
 assert.equal(rows(run)[0].findings[0].rule,'UI_OVERFLOW');
});

test('incomplete navigation remains NOT VERIFIED and exception text is not exposed',t=>{
 const run=cli(['--viewport','1180','--count','2'],{KVL_PLAYWRIGHT_PATH:mockBrowser(t,'navigation-error')});
 assert.equal(run.status,2);
 assert.equal(rows(run).length,2);
 assert.ok(rows(run).every(row=>row.outcome==='NOT VERIFIED'&&!row.complete));
 assert.ok(!(run.stdout+run.stderr).includes('private-fixture-sentinel'));
});

test('browser startup failure cannot emit a passing shard',t=>{
 const run=cli(['--viewport','1180','--count','1'],{KVL_PLAYWRIGHT_PATH:mockBrowser(t,'launch-error')});
 assert.equal(run.status,2);
 assert.equal(rows(run)[0].id,'ui:runner');
 assert.equal(rows(run)[0].outcome,'NOT VERIFIED');
 assert.ok(!(run.stdout+run.stderr).includes('private-fixture-sentinel'));
});

test('completed check is streamed before browser shutdown; a killed process is not success',async t=>{
 const child=spawn(process.execPath,[entry,'.','--viewport','1180','--count','1'],{
  env:{...process.env,KVL_PLAYWRIGHT_PATH:mockBrowser(t,'hang-after-result')},stdio:['ignore','pipe','pipe']
 });
 let output='';
 await new Promise((resolve,reject)=>{
  const timer=setTimeout(()=>{child.kill('SIGKILL');reject(new Error('check was not streamed'));},5000);
  child.stdout.on('data',data=>{
   output+=data.toString();
   if(output.includes('\n')){clearTimeout(timer);child.kill('SIGTERM');}
  });
  child.on('error',reject);
  child.on('exit',(code,signal)=>{
   clearTimeout(timer);
   try{assert.equal(code,null);assert.equal(signal,'SIGTERM');resolve();}catch(error){reject(error);}
  });
 });
 assert.equal(JSON.parse(output.trim()).id,oldIDs[0]);
 assert.equal(JSON.parse(output.trim()).outcome,'PASS');
});

function rosterPage({native=false,cup=false,wrongProfile=false,missingTeam=false}={}){
 let selected=false,teamClicked=false,athleteClicked=false;
 const choice='11/Synthetic Player',name='Synthetic Player';
 const row={dataset:{choice},getClientRects:()=>[{}],
  getAttribute:()=>selected?'true':'false',querySelector:()=>({textContent:name})};
 const detail={hidden:false,getClientRects:()=>[{}],
  querySelector:()=>({textContent:wrongProfile?'Other Player':name})};
 const document={querySelector:()=>detail,querySelectorAll:selector=>
  selector==='[data-roster-player]'?(cup?[{textContent:name,getClientRects:()=>[{}]}]:[]):native?[row]:[]};
 const athlete={first(){return this;},async count(){return native?1:0;},async getAttribute(){return choice;},
  locator:selector=>({async innerText(){return name;},async click(){
   assert.equal(selector,'.kvlrv2-number');athleteClicked=true;selected=true;
  }})};
 const team={first(){return this;},async count(){return missingTeam?0:1;},async click(){teamClicked=true;}};
 return {locator:selector=>selector.includes('participant-button')?team:athlete,
  async waitForFunction(fn,argument){
   assert.ok(teamClicked,'roster inspected before team was opened');
   const complete=vm.runInNewContext('('+fn.toString()+')(argument)',{document,argument});
   if(!complete)throw new Error('roster predicate incomplete');
  },get athleteClicked(){return athleteClicked;}};
}

test('native V-League roster without legacy rows requires selected athlete and matching profile',async()=>{
 const page=rosterPage({native:true});
 assert.equal(await inspectRoster(page,'v-league-men-2026-27'),true);
 assert.equal(page.athleteClicked,true);
});

test('Cup retains its existing visible roster contract',async()=>{
 const page=rosterPage({cup:true});
 assert.equal(await inspectRoster(page,'kovo-cup-women-2026'),true);
 assert.equal(page.athleteClicked,false);
});

test('wrong player profile or legacy-only rows cannot pass native V-League check',async()=>{
 await assert.rejects(inspectRoster(rosterPage({native:true,wrongProfile:true}),'v-league-women-2026-27'));
 await assert.rejects(inspectRoster(rosterPage({cup:true}),'v-league-men-2026-27'));
 assert.equal(await inspectRoster(rosterPage({missingTeam:true}),'v-league-men-2026-27'),false);
});
