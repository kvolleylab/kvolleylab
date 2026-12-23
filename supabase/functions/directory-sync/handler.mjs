// The workflow requests a short-lived GitHub identity bound to these exact bytes.
export const issuer='https://token.actions.githubusercontent.com';
const repo='kvolleylab/kvolleylab', ref='refs/heads/main';
const workflow=repo+'/.github/workflows/directory-sync.yml@'+ref;
const fields=['id','scope','name','english','gender','level','team','position','jersey','season','nationality'];
export async function audience(bytes){
  const hash=new Uint8Array(await crypto.subtle.digest('SHA-256',bytes));
  return 'kvl-directory-v1-'+Array.from(hash,x=>x.toString(16).padStart(2,'0')).join('');
}
export function authorized(c){
  return c?.iss===issuer && c.repository===repo && c.repository_id==='1267923840'
    && c.repository_owner_id==='293255989' && c.ref===ref && c.ref_type==='branch'
    && c.workflow_ref===workflow && (!c.job_workflow_ref||c.job_workflow_ref===workflow)
    && c.workflow_sha===c.sha && /^[0-9a-f]{40}$/.test(c.sha)
    && ['schedule','workflow_dispatch'].includes(c.event_name)
    && /^[1-9][0-9]{0,15}$/.test(c.run_number) && c.runner_environment==='github-hosted';
}
const reply=(status,body={ok:false})=>Response.json(body,{status,headers:{'cache-control':'no-store'}});
export function endpoint(verify,sync){
  return async request=>{
    if(request.method!=='POST')return reply(405);
    const token=request.headers.get('authorization')?.match(/^Bearer (\S+)$/)?.[1];
    if(!token)return reply(401);
    let c;
    try{c=await verify(token)}catch{return reply(401)}
    if(!authorized(c))return reply(403);
    try{
      const bytes=await request.arrayBuffer();
      if(bytes.byteLength>1500000 || c.aud!==await audience(bytes))return reply(403);
      const body=JSON.parse(new TextDecoder().decode(bytes));
      if(typeof body.dryRun!=='boolean'||!Array.isArray(body.rows)||!body.rows.length||
        body.rows.some(r=>!r||Object.keys(r).length!==fields.length||fields.some(k=>typeof r[k]!=='string'
          ||r[k].length>100||/[\x00-\x1f]/.test(r[k]))))return reply(400);
      let resources;
      if(Object.hasOwn(body,'resources')){
        if(typeof body.resources!=='string')return reply(400);
        const compressed=Uint8Array.from(atob(body.resources),c=>c.charCodeAt(0));
        const stream=new Blob([compressed]).stream().pipeThrough(new DecompressionStream('gzip'));
        let total=0;
        const chunks=[];
        for await(const chunk of stream){
          total+=chunk.byteLength;
          if(total>5000000)return reply(400);
          chunks.push(chunk);
        }
        resources=JSON.parse(await new Blob(chunks).text());
        if(!resources||typeof resources!=='object'||Array.isArray(resources))return reply(400);
      }
      const changed=await sync(body.rows,c.sha,c.run_number,body.dryRun,resources);
      if(resources)return reply(200,{ok:true,changed,dryRun:body.dryRun,resources:true});
      return reply(200,{ok:true,changed,dryRun:body.dryRun});
    }catch{return reply(409)}
  };
}
