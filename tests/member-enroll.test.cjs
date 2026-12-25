const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {PGlite} = require('@electric-sql/pglite');
const opened = '2025-01-01T00:00:00Z';
const site = 'https://kvolleylab.com';

test('only verified caller is passed to enrollment',async()=>{
  const {endpoint} = await import('../supabase/functions/member-enroll/handler.mjs');
  const calls = [];
  const handler = (date=opened)=>endpoint(async token=>token==='invalid'?null:{
    id:'caller',email:'member@example.test',email_confirmed_at:token==='unverified'?null:opened,
    is_anonymous:token==='guest'
  },async (id,date)=>{calls.push([id,date]);return true},date);
  const request = (token,origin=site)=>new Request(site,{method:'POST',
    headers:{origin,authorization:token?'Bearer '+token:''},
    body:JSON.stringify({id:'other',role:'admin'})});
  for (const date of ['', 'invalid','2999-01-01']) assert.equal((await handler(date)(request('ok'))).status,403);
  for (const token of ['','guest','invalid','unverified']) assert.equal((await handler()(request(token))).ok,false);
  assert.equal((await handler()(request('ok','https://example.test'))).status,403);
  assert.equal((await handler()(request('ok'))).status,200);
  assert.deepEqual(calls,[['caller',opened]]);
});

test('private enrollment never updates existing membership or grants admin rights',async()=>{
  const db = new PGlite();
  try {
    await db.exec(`create role anon; create role authenticated;
      create schema auth; create schema kvl_admin_private;
      create table auth.users(id uuid primary key, email text,created_at timestamptz,
        confirmation_sent_at timestamptz,email_confirmed_at timestamptz,
        raw_app_meta_data jsonb,is_anonymous boolean,deleted_at timestamptz,banned_until timestamptz);
      create table kvl_admin_private.admin_accounts(user_id uuid primary key,active boolean);`);
    for(const file of ['20261110142211_member_access_foundation_v1','20261224001000_member_enroll'])
      await db.exec(fs.readFileSync('supabase/migrations/'+file+'.sql','utf8'));
    const id = crypto.randomUUID();
    const call = async()=> (await db.query('select kvl_members_private.enroll_email($1,$2) ok',[id,opened])).rows[0].ok;
    await db.query(`insert into auth.users values ($1,'test@example.test',now(),now(),null,
      '{"provider":"email"}',false,null,null)`,[id]);
    assert.equal(await call(),false);
    await db.exec('update auth.users set email_confirmed_at=now()');
    for(const change of ["created_at='2020-01-01'",'is_anonymous=true','deleted_at=now()',
      "banned_until=now()+interval '1 day'",'confirmation_sent_at=null',"raw_app_meta_data='{}'"]){
      await db.exec('begin; update auth.users set '+change);
      assert.equal(await call(),false,change);
      await db.exec('rollback');
    }
    await db.exec('insert into kvl_admin_private.admin_accounts select id,true from auth.users');
    assert.equal(await call(),false);
    await db.exec('update kvl_admin_private.admin_accounts set active=false');
    assert.equal(await call(),false);
    await db.exec('delete from kvl_admin_private.admin_accounts');
    assert.equal(await call(),true);
    assert.equal(await call(),true);
    const rows = async()=> (await db.query('select * from kvl_members_private.member_accounts')).rows;
    assert.equal((await rows()).length,1);
    assert.equal((await rows())[0].identity_verified,false);
    for(const state of ["status='suspended'","status='pending'","status='active',active=false"]){
      await db.exec('update kvl_members_private.member_accounts set '+state);
      const before = await rows();
      assert.equal(await call(),false);
      assert.deepEqual(await rows(),before);
    }
    for(const role of ['anon','authenticated']){
      const r=await db.query("select has_function_privilege($1,'kvl_members_private.enroll_email(uuid,timestamptz)','execute') ok",[role]);
      assert.equal(r.rows[0].ok,false);
    }
  } finally {await db.close()}
});
