import test from 'node:test';
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import {applyCommand} from '../assets/js/draft-board-core.mjs';
import {replay,firstChange,compareEvidence} from '../scripts/quality_audit/draft_storage_v2.mjs';

const original=JSON.parse(fs.readFileSync(new URL('./fixtures/draft-board-empty-2026-27.json',import.meta.url)));
const move=(before,venue)=>applyCommand(before,{type:'event',value:{venue},reason:'private-example'},
    {actor:'operator-example',id:'edit-'+before.revision,now:'2026-12-11T00:00:00.000Z'});
const after=move(original,'venue-example');
const file='data/drafts/2026-27/men.json';

test('replay requires exact edit, audit prefix and content, ignoring no-op saves',()=>{
  const edited=move(after,'new venue');
  assert.equal(replay(after,edited,'M').after,2);
  assert.throws(()=>replay(original,after,'W'));
  assert.throws(()=>replay(after,move(after,'venue-example'),'M'));
  for(const tamper of [s=>s.audit[0].reason='rewrite',s=>s.audit[1].before.venue='hidden',
    s=>s.audit[1].actor='',s=>s.audit[1].revision++,s=>s.updated_at=null,s=>s.event.note='unlogged']) {
    const bad=structuredClone(edited);tamper(bad);
    assert.throws(()=>replay(after,bad,'M'));
  }
});

test('isolated Git first edit includes a reverted change and never relies on author or message',t=>{
  const root=fs.mkdtempSync(path.join(os.tmpdir(),'kvl-branch-'));
  t.after(()=>fs.rmSync(root,{force:true,recursive:true}));
  const git=(...a)=>execFileSync('git',a,{cwd:root,encoding:'utf8',stdio:['ignore','pipe','pipe']}).trim();
  git('init','-q');
  const commit=(p,value)=>{
    fs.mkdirSync(path.dirname(path.join(root,p)),{recursive:true});
    fs.writeFileSync(path.join(root,p),JSON.stringify(value,null,2)+'\n');
    git('add',p);
    git('-c','user.name=Fixture','-c','user.email=fixture@example.invalid','-c','commit.gpgsign=false',
      'commit','-qm','scheduled data update');
    git('update-ref','refs/remotes/origin/data/draft-board','HEAD');
    return git('rev-parse','HEAD');
  };
  const base=commit(file,original);
  assert.equal(firstChange(root,base),null);
  commit('unrelated.json',true);
  assert.equal(firstChange(root,base),null);
  const change=commit(file,after);
  const evidence=firstChange(root,base);
  assert.equal(evidence.commit,change);
  assert.equal(evidence.before,0);assert.equal(evidence.after,1);
  assert.doesNotMatch(JSON.stringify(evidence),/operator-example|private-example|venue-example/);
  assert.equal(compareEvidence(evidence,null,null),'INCOMPLETE');
  commit(file,original);
  assert.deepEqual(firstChange(root,base),evidence);
  assert.throws(()=>firstChange(root,change));
  assert.throws(()=>firstChange(root,'a'.repeat(40)));
});

test('all six public observations must follow authenticated readback; a match still requires review',()=>{
  const edit={division:'M',before:0,after:1,model:'d'.repeat(64),
    commit:'a'.repeat(40),oldBlob:'b'.repeat(40),blob:'c'.repeat(40)};
  const ui={origin:'https://kvolleylab.com',page:'/v-league-draft.html',branch:'data/draft-board',
    file,permission:'push',actorMatched:true,authRevision:0,putBase:edit.oldBlob,commit:edit.commit,
    putBlob:edit.blob,savedRevision:1,readBlob:edit.blob,readRevision:1,readAt:'2026-12-13T01:01:00Z'};
  const report={kind:'draft-public-ui-read-only',base_url:ui.origin,public_ui_outcome:'PASS',
    production_writes_performed:false,runtime_read_outcome:'PASS',started_at:'2026-12-13T01:02:00Z',
    finished_at:'2026-12-13T01:03:00Z',results:[]};
  for(const gender of ['M','W']) for (const width of [360,390,1440]) {
    report.results.push({id:'draft:public-ui:'+gender+':'+width,outcome:'PASS',
      asset_verification:{outcome:'PASS'},resource_verification:{outcome:'PASS'},
      network_guard:{non_read_attempts:0},screenshot_sha256:'e'.repeat(64),observed:{
        gender,runtime_read_confirmed:true,source_fallback:false,rendered_revision:1,
        source:{kind:'runtime',ref:ui.branch,path:gender==='M'?file:file.replace('men','women'),
                revision:1,git_blob_sha:edit.blob,model_sha256:edit.model}}});
  }
  assert.equal(compareEvidence(edit,ui,report),'MATCH_REQUIRES_REVIEW');
  for(const key of Object.keys(ui))assert.equal(compareEvidence(edit,{...ui,[key]:null},report),'INCOMPLETE',key);
  for(const tamper of [s=>s.results.pop(),s=>s.results[0].observed.source.kind='static',
      s=>s.results[0].observed.source.model_sha256='f'.repeat(64),s=>s.results[1].observed.rendered_revision++,
      s=>s.results[1].network_guard.non_read_attempts++,s=>s.started_at='2026-12-12T00:00:00Z']) {
    const copy=structuredClone(report);tamper(copy);
    assert.equal(compareEvidence(edit,ui,copy),'INCOMPLETE');
  }
});
