const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs');
const {PGlite}=require('@electric-sql/pglite');
test('request requires active account, fixed input, single use claim, expiry and quotas',async()=>{
 const db=new PGlite();
 try{
  await db.exec('create role anon;create role authenticated;create schema auth;create table auth.users(id uuid primary key);create schema kvl_admin_private;create table kvl_admin_private.admin_accounts(user_id uuid primary key,active boolean);');
  for(const migration of ['20261110142211_member_access_foundation_v1','20261227030000_member_request'])
   await db.exec(fs.readFileSync('supabase/migrations/'+migration+'.sql','utf8'));
  const id=crypto.randomUUID();
  await db.query('insert into auth.users values ($1)',[id]);
  const {endpoint}=await import('../supabase/functions/member-request/handler.mjs');
  const scalar=async(sql,params)=>(await db.query(sql,params)).rows[0].value;
  const base='https://local/member-request',origin='https://kvolleylab.com';
  const send=(data,token='valid',source=origin)=>api(new Request(base,{method:'POST',headers:{origin:source,authorization:'Bearer '+token,'Content-Type':'application/json'},body:JSON.stringify(data)}));
  const claim=raw=>api(new Request(base+'/claim',{method:'POST',headers:{'Content-Type':'application/json'},body:raw}));
  let captured;
  const api=endpoint({
   getUser:async token=>token==='invalid'?null:{id,is_anonymous:token==='anon',email_confirmed_at:'ok',email:'fixture@example.test'},
   issue:(user,hash)=>scalar('select kvl_requests_private.issue($1,$2) value',[user,hash]),
   claim:hash=>scalar('select kvl_requests_private.claim($1) value',[hash]),
   deliver:async raw=>{captured=raw;return true}
  });
  const body={message:'오탈자 정정을 요청합니다.',category:'자료 정정',to:'other@example.test',reply:'spoof@example.test'};
  for(const token of ['anon','invalid',''])assert.equal((await send(body,token)).status,401);
  assert.equal((await send(body,'valid','https://example.com')).status,403);
  assert.equal((await send({...body,message:' '})).status,400);
  assert.equal((await send({...body,message:'가'.repeat(2001)})).status,400);
  assert.equal((await send(body)).status,403);
  await db.exec('insert into kvl_members_private.member_accounts(user_id) select id from auth.users');
  assert.equal((await send(body)).status,200);
  assert.equal(JSON.parse(captured).reply,'');
  assert.equal(JSON.parse(captured).to,undefined);
  assert.equal((await claim(captured+' ')).status,403);
  assert.equal((await claim(captured)).status,200);
  assert.equal((await claim(captured)).status,403);
  assert.equal((await send(body)).status,429);
  const age=()=>db.exec("update kvl_requests_private.tickets set created_at=created_at-interval '2 minutes'");
  await age();
  assert.equal((await send({...body,contact:true})).status,200);
  assert.equal(JSON.parse(captured).reply,'fixture@example.test');
  await db.exec("update kvl_members_private.member_accounts set status='suspended'");
  assert.equal((await claim(captured)).status,403);
  assert.equal((await send(body)).status,403);
  await db.exec('insert into kvl_admin_private.admin_accounts select id,true from auth.users');
  await age();
  assert.equal((await claim(captured)).status,403);
  for(let i=0;i<3;i++){assert.equal((await send(body)).status,200);await age()}
  assert.equal((await send(body)).status,429);
  assert.equal(await scalar("select has_schema_privilege('authenticated','kvl_requests_private','usage') value",[]),false);
 }finally{await db.close()}
});
