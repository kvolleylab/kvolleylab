-- Use scripts/render_directory_sql_test.py to insert the lookup body.
-- No persistent objects or production accounts are used.
with actors(actor,expected) as (values ('admin',3),('member',2),('pending',0),('suspended',0),
  ('inactive',0),('old_admin',0),('unknown',0),(null,0)),
admins(user_id,active) as (values ('admin',true),('old_admin',false)),
members(user_id,active,status) as (values ('member',true,'active'),('pending',true,'pending'),
  ('suspended',true,'suspended'),('inactive',false,'active')),
players(id,scope,name,english,gender,level,team,position,jersey,season,nationality,private_note) as (
  values ('KVL-P-000001','domestic','가','','M','university','서울','S','6','2026','KOR','secret'),
  ('KVL-P-000002','vleague','나','','W','professional','서울','OP','1','2026-27','CUB','secret'),
  ('KVL-I-000003','international','다','','M','international','도쿄','L','3','2026','JPN','secret')
), queries(target,term,cursor_id) as (values (null::text,'',''),('KVL-I-000003','',''),
  ('KVL-P-000002','',''),(null,'도쿄',''),(null,'%',''),(null,'','KVL-P-000001')),
results as (
  select actor,expected,target,term,cursor_id,(__LOOKUP__) as result
  from actors cross join queries
)
select count(*) as cases, count(*) filter(where case when expected=0 then result is not null
  else result is null or result::text like '%secret%' or result::text like '%scope%'
    or jsonb_array_length(result->'players')<>case
      when term='%' then 0 when target='KVL-I-000003' or term='도쿄' then (actor='admin')::int
      when target is not null or cursor_id<>'' then 1 else expected end end) as failed
from results;
