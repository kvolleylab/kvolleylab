import test from 'node:test';
import assert from 'node:assert/strict';
import {endpoint} from '../supabase/functions/directory-read/handler.mjs';
import {endpoint as ingest,issuer,audience} from '../supabase/functions/directory-sync/handler.mjs';
import {prepare} from '../scripts/sync_directory.mjs';

test('authorized server keys only, no caller-provided account, path or role',async()=>{
 let calls=0;
 const handle=endpoint(async id=>({id,is_anonymous:id==='guest'}),async(actor,key)=>{
   calls++;
   assert.equal(actor,'user');
   if(key==='offline')throw Error('internal');
   if(key==='league')return {value:[]};
 });
 async function send(body,token='user',origin='https://kvolleylab.com'){
   const r=await handle(new Request('https://example.org',{method:'POST',
     headers:{authorization:'Bearer '+token,origin},body:JSON.stringify(body)}));
   assert.equal(r.headers.get('cache-control'),'private, no-store');
   if(!r.ok)assert.deepEqual(await r.json(),{ok:false});
   return r.status;
 }
 for(const body of [{key:'../data'},{key:'league',actor:'me'},{key:'league',role:'admin'},null,{},[]])
   assert.equal(await send(body),400);
 assert.equal(await send({key:'league'},'guest'),401);
 assert.equal(await send({key:'league'},'user','https://example.org'),403);
 assert.equal(calls,0);
 assert.equal(await send({key:'league'}),200);
 assert.equal(await send({key:'bad'}),403);
 assert.equal(await send({key:'offline'}),503);
});

test('signed opt-in transport includes the complete server snapshot only when enabled',async()=>{
 process.env.KVL_DIRECTORY_READERS='true';
 const bytes=await prepare('.',true);
 delete process.env.KVL_DIRECTORY_READERS;
 const ref='refs/heads/main',repository='kvolleylab/kvolleylab',sha='a'.repeat(40);
 const aud=await audience(bytes);
 let passed=false;
 const handler=ingest(async()=>({iss:issuer,aud,repository,repository_id:'1267923840',
   repository_owner_id:'293255989',ref,ref_type:'branch',workflow_sha:sha,sha,
   workflow_ref:repository+'/.github/workflows/directory-sync.yml@'+ref,
   event_name:'schedule',run_number:'5',runner_environment:'github-hosted'}),
   async(rows,revision,n,preview,resources)=>{
     passed=preview&&revision===sha&&Object.keys(resources).length===43&&
       resources.international.admin&&resources.international.value.length===221&&
       !resources.league.admin&&resources.timeline.value.every(p=>p.player_id.startsWith('KVL-P-'));
     return 0;
   });
 const response=await handler(new Request('https://example.org',{method:'POST',
   headers:{authorization:'Bearer test'},body:bytes}));
 assert.equal(response.status,200);
 assert.ok(passed);
 assert.deepEqual(await response.json(),{ok:true,changed:0,dryRun:true,resources:true});
});
