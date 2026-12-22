-- Standalone read model. Only the server database connection can read this schema.
begin;
create schema kvl_directory_private;
revoke all on schema kvl_directory_private from public, anon, authenticated, service_role;
create table kvl_directory_private.players (
  id text primary key check (id ~ '^KVL-[PI]-[0-9]{6}$'),
  scope text not null check (scope in ('domestic','vleague','international')),
  name varchar(100) not null check (length(trim(name))>0),
  english varchar(100) not null,
  gender text not null check (gender in ('M','W')),
  level text not null check (level in ('middle_school','high_school','university','national','professional','international')),
  team varchar(100) not null,
  position varchar(100) not null,
  jersey varchar(100) not null,
  season varchar(100) not null,
  nationality varchar(100) not null,
  check ((scope='international')=(id like 'KVL-I-%')),
  check ((scope='international')=(level='international')),
  check ((scope='vleague')=(level='professional')),
  check (scope<>'domestic' or nationality in ('','KOR'))
);
alter table kvl_directory_private.players enable row level security;
revoke all on kvl_directory_private.players from public, anon, authenticated, service_role;

create function kvl_directory_private.lookup(actor uuid, target text, term text, cursor_id text)
returns jsonb language sql stable security invoker set search_path = '' as $lookup$
with entitlement as (
  select exists(select 1 from kvl_admin_private.admin_accounts where user_id=actor and active) as admin,
         exists(select 1 from kvl_members_private.member_accounts where user_id=actor and active and status='active') as member
), permitted as (
  select p.id,p.name,p.english,p.gender,p.level,p.team,p.position,p.jersey,p.season,p.nationality
  from kvl_directory_private.players p cross join entitlement e
  where (e.admin or (e.member and p.scope in ('domestic','vleague')))
    and case when target is not null then p.id=target
      else p.id>cursor_id and (strpos(lower(p.name),lower(term))>0
        or strpos(lower(p.english),lower(term))>0 or strpos(lower(p.team),lower(term))>0) end
  order by p.id limit 26
)
select case when admin or member then jsonb_build_object(
  'players',coalesce((select jsonb_agg(to_jsonb(r) order by r.id) from
      (select * from permitted order by id limit 25) r),'[]'::jsonb),
  'more',(select count(*)>25 from permitted))
end from entitlement
$lookup$;
revoke all on function kvl_directory_private.lookup(uuid,text,text,text) from public, anon, authenticated, service_role;
commit;
