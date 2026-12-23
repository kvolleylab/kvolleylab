begin;
create table kvl_directory_private.resources(
  key text primary key check(key ~ '^[a-z][a-z0-9-]{0,64}$'),
  admin_only boolean not null,
  payload jsonb not null,
  revision text not null check(revision ~ '^[a-f0-9]{40}$')
);
alter table kvl_directory_private.resources enable row level security;
revoke all on kvl_directory_private.resources from public, anon, authenticated, service_role;

create function kvl_directory_private.read_resource(actor uuid, requested text)
returns table(value jsonb) language sql stable security invoker set search_path='' as $$
with rights as (
  select exists(select 1 from kvl_admin_private.admin_accounts where user_id=actor and active) as admin,
         exists(select 1 from kvl_members_private.member_accounts where user_id=actor and active and status='active') as member
)
select case when not admin and requested='international' then '[]'::jsonb else r.payload end
from rights join kvl_directory_private.resources r
  on r.key=case when admin and requested='timeline' then 'timeline-all' else requested end
where admin or (member and (not r.admin_only or requested='international'))
$$;
revoke all on function kvl_directory_private.read_resource(uuid,text) from public, anon, authenticated, service_role;
create function kvl_directory_private.refresh_resources(bundle jsonb, sha text, preview boolean)
returns void language plpgsql security invoker set search_path='' as $$
declare
  members text[] = array['inha','danyang','identity', 'league', 'league-men', 'league-women', 'national-team-context-v1', 'national-team-history-2006-2007', 'national-team-history-2010-2011', 'national-team-history-2012-2013', 'national-team-history-2014-2015', 'national-team-history-2016-2017', 'national-team-history-2018-2019', 'national-team-history-v1', 'national-team-research-2010-u20', 'national-team-roster-2010-u18', 'national-team-roster-2012-u20', 'national-team-roster-2014-u18', 'national-team-roster-2019-u19', 'national-team-status-2015-corrections', 'national-team-world-u23-2015', 'part-1', 'part-2', 'part-3', 'part-4', 'pro-history', 'school', 'school-index', 'timeline', 'university', 'women-cup', 'women-league'];
  admins text[] = array['clubs', 'entries', 'france', 'growth', 'international', 'pair', 'sample', 'sample-history', 'six', 'timeline-all', 'world'];
begin
  if preview is null or bundle is null or jsonb_typeof(bundle)<>'object'
    or not (bundle ?& (members||admins))
    or exists(select from jsonb_each(bundle) r where not (r.key=any(members||admins))
      or (r.value->'admin') is distinct from to_jsonb(r.key=any(admins))
      or (r.value->>'value') is null
      or (r.key=any(members) and strpos((r.value->'value')::text,'KVL-I-')>0))
    then raise exception 'Review directory resources'; end if;
  if preview then return; end if;
  if not exists(select from kvl_directory_private.sync_state where singleton and last_sha=sha)
    then raise exception 'Revision mismatch'; end if;
  insert into kvl_directory_private.resources(key,admin_only,payload,revision)
    select r.key,r.key=any(admins),r.value->'value',sha from jsonb_each(bundle) r
  on conflict(key) do update set payload=excluded.payload,revision=excluded.revision,
    admin_only=excluded.admin_only
  where resources.payload is distinct from excluded.payload or resources.admin_only<>excluded.admin_only;
end $$;
revoke all on function kvl_directory_private.refresh_resources(jsonb,text,boolean) from public, anon, authenticated, service_role;
commit;
