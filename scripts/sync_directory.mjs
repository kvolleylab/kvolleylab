import {execFileSync} from 'node:child_process';
import {gzipSync} from 'node:zlib';
import builder from './player_directory.cjs';
import {audience} from '../supabase/functions/directory-sync/handler.mjs';
const url='https://byaukvbwdhextiqycrds.supabase.co/functions/v1/directory-sync';
const env=process.env;
export async function prepare(dir,dryRun){
  const input=await builder.catalog(dir);
  const rows=builder.directory(input);
  const counts=builder.summary(rows);
  if(!counts.domestic||!counts.international||!counts.vleague||!input.rows.length)
    throw Error('Incomplete snapshot');
  const payload={rows,dryRun};
  if(env.KVL_DIRECTORY_READERS==='true'){
    const snapshot=execFileSync('python3',['-B','scripts/directory_release.py','--pipe'],
      {cwd:dir,maxBuffer:5000000,stdio:['ignore','pipe','ignore']});
    payload.resources=gzipSync(snapshot).toString('base64');
  }
  return new TextEncoder().encode(JSON.stringify(payload));
}
async function run(){
  if(env.GITHUB_REPOSITORY!=='kvolleylab/kvolleylab'||env.GITHUB_REF!=='refs/heads/main'||
     !['schedule','workflow_dispatch'].includes(env.GITHUB_EVENT_NAME))throw Error();
  const dryRun=env.GITHUB_EVENT_NAME!=='schedule' && env.APPLY!=='true';
  const bytes=await prepare('.',dryRun);
  const head=await fetch('https://api.github.com/repos/kvolleylab/kvolleylab/git/ref/heads/main',{
    headers:{Authorization:'Bearer '+env.GH_TOKEN},redirect:'error',signal:AbortSignal.timeout(15000)});
  if(!head.ok||(await head.json()).object.sha!==env.GITHUB_SHA)throw Error();
  const auth=new URL(env.ACTIONS_ID_TOKEN_REQUEST_URL);
  auth.searchParams.set('audience',await audience(bytes));
  const issued=await fetch(auth,{headers:{Authorization:'Bearer '+env.ACTIONS_ID_TOKEN_REQUEST_TOKEN},
    redirect:'error',signal:AbortSignal.timeout(15000)});
  if(!issued.ok)throw Error();
  const {value}=await issued.json();
  if(!value)throw Error();
  const result=await fetch(url,{method:'POST',headers:{Authorization:'Bearer '+value,
    'Content-Type':'application/json'},body:bytes,redirect:'error',signal:AbortSignal.timeout(45000)});
  if(!result.ok)throw Error();
  const report=await result.json();
  if(env.KVL_DIRECTORY_READERS==='true'&&report.resources!==true)throw Error();
  if(report.ok!==true||report.dryRun!==dryRun||!Number.isSafeInteger(report.changed))throw Error();
  console.log(dryRun?'Preview':'Applied','changed rows:',report.changed);
}
if(import.meta.main)run().catch(()=>{console.error('Directory sync failed. Verify source, controls and server state.');process.exitCode=1});
