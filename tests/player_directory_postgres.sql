-- Only run inside the ephemeral test cluster.
create role anon;
create role authenticated;
create role service_role;
create schema kvl_members_private;
create schema kvl_admin_private;
create table kvl_admin_private.admin_accounts(user_id uuid,active boolean);
create table kvl_members_private.member_accounts(user_id uuid,active boolean,status text);
\ir ../supabase/migrations/20261223011000_private_player_directory.sql
insert into kvl_members_private.member_accounts values ('00000000-0000-0000-0000-000000000001',true,'active');
insert into kvl_admin_private.admin_accounts values ('00000000-0000-0000-0000-000000000002',true);
insert into kvl_directory_private.players
select 'KVL-P-'||lpad(i::text,6,'0'), 'vleague','선수','','M','professional','팀','S','1','2026-27','CUB'
from generate_series(1,26) i;
insert into kvl_directory_private.players values ('KVL-I-000001','international','선수','','M','international','팀','S','1','','CUB');
do $$
declare
  m uuid='00000000-0000-0000-0000-000000000001';
  a uuid='00000000-0000-0000-0000-000000000002';
  r jsonb;
  principal text;
begin
  foreach principal in array array['anon','authenticated','service_role'] loop
    assert not has_schema_privilege(principal,'kvl_directory_private','usage');
    assert not has_table_privilege(principal,'kvl_directory_private.players','select');
    assert not has_function_privilege(principal,'kvl_directory_private.lookup(uuid,text,text,text)','execute');
  end loop;
  r=kvl_directory_private.lookup(m,null,'선수','');
  assert jsonb_array_length(r->'players')=25 and (r->>'more')::boolean;
  assert r->'players'->0->>'id'='KVL-P-000001';
  assert jsonb_array_length(kvl_directory_private.lookup(m,null,'','KVL-P-000025')->'players')=1;
  assert jsonb_array_length(kvl_directory_private.lookup(m,'KVL-I-000001','','')->'players')=0;
  assert jsonb_array_length(kvl_directory_private.lookup(a,'KVL-I-000001','','')->'players')=1;
  update kvl_members_private.member_accounts set status='suspended';
  assert kvl_directory_private.lookup(m,null,'','') is null;
  update kvl_admin_private.admin_accounts set active=false;
  assert kvl_directory_private.lookup(a,null,'','') is null;
end $$;
