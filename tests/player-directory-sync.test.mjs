import test from 'node:test';
import assert from 'node:assert/strict';
import {endpoint,issuer,audience,authorized} from '../supabase/functions/directory-sync/handler.mjs';
import {prepare} from '../scripts/sync_directory.mjs';
const revision='a'.repeat(40);
const claims={iss:issuer,repository:'kvolleylab/kvolleylab',repository_id:'1267923840',
  repository_owner_id:'293255989',ref:'refs/heads/main',ref_type:'branch',
  workflow_ref:'kvolleylab/kvolleylab/.github/workflows/directory-sync.yml@refs/heads/main',
  event_name:'schedule',workflow_sha:revision,sha:revision,run_number:'1',runner_environment:'github-hosted'};
const req=(body,token='valid')=>new Request('https://example.test',{method:'POST',headers:{authorization:'Bearer '+token},body});
test('only production job with an exact revision can submit',()=>{
  assert.ok(authorized(claims));
  assert.ok(authorized({...claims,event_name:'workflow_dispatch'}));
  for(const key of Object.keys(claims))assert.equal(authorized({...claims,[key]:'wrong'}),false,key);
  assert.equal(authorized({...claims,job_workflow_ref:'untrusted'}),false);
});
test('signed request binds the body and preview flag, no private fields in response',async()=>{
  const bytes=await prepare('.',true);
  let calls=0;
  const aud=await audience(bytes);
  const handler=endpoint(async token=>{if(token!=='valid')throw Error();return {...claims,aud}},
    async(rows,sha,run,check)=>{
      calls++;assert.equal(check,true);assert.equal(sha,revision);assert.equal(run,'1');
      assert.ok(rows.length>0);return 0;
    });
  assert.equal((await handler(req(bytes,'bad'))).status,401);
  const body=JSON.parse(new TextDecoder().decode(bytes));
  body.dryRun=false;
  assert.equal((await handler(req(JSON.stringify(body)))).status,403);
  assert.deepEqual(await (await handler(req(bytes))).json(),{ok:true,changed:0,dryRun:true});
  assert.equal(calls,1);
});
test('malformed inputs and database refusals never disclose data',async()=>{
  for (const rows of [[],[{salary:100}],[null]]){
    const body=JSON.stringify({rows,dryRun:false});
    const aud=await audience(new TextEncoder().encode(body));
    const handler=endpoint(async()=>({...claims,aud}),()=>{throw Error()});
    assert.equal((await handler(req(body))).status,400);
  }
  const bytes=await prepare('.',false),aud=await audience(bytes);
  const handler=endpoint(async()=>({...claims,aud}),()=>{throw Error('sensitive')});
  const r=await handler(req(bytes));assert.equal(r.status,409);assert.deepEqual(await r.json(),{ok:false});
});
