-- No request content, email address or login token is stored here.
create schema if not exists kvl_requests_private;
revoke all on schema kvl_requests_private from public, anon, authenticated;
create table kvl_requests_private.tickets (
  ticket text primary key check(ticket ~ '^[0-9a-f]{64}$'),
  actor uuid not null references auth.users(id) on delete cascade,
  created_at timestamptz not null default clock_timestamp(),
  claimed boolean not null default false
);
alter table kvl_requests_private.tickets enable row level security;
revoke all on kvl_requests_private.tickets from public,anon,authenticated;
create index request_time on kvl_requests_private.tickets(created_at);
create function kvl_requests_private.allowed(uid uuid) returns boolean
language sql stable security invoker set search_path='' as $$
  select exists(select from kvl_admin_private.admin_accounts where user_id=uid and active)
    or exists(select from kvl_members_private.member_accounts where user_id=uid and active and status='active')
$$;
create function kvl_requests_private.issue(uid uuid, digest text) returns int
language plpgsql security invoker set search_path='' as $$
begin
  if not kvl_requests_private.allowed(uid) then return 403; end if;
  perform pg_advisory_xact_lock(74829, 17270);
  delete from kvl_requests_private.tickets where created_at < clock_timestamp()-interval '24 hours';
  if (select count(*) from kvl_requests_private.tickets)>=80
    or (select count(*) from kvl_requests_private.tickets where actor=uid)>=5
    or exists(select from kvl_requests_private.tickets where actor=uid and created_at>clock_timestamp()-interval '60 seconds')
    then return 429; end if;
  insert into kvl_requests_private.tickets(ticket,actor) values(digest,uid);
  return 200;
end $$;
create function kvl_requests_private.claim(digest text) returns boolean
language sql security invoker set search_path='' as $$
  with used as (
    update kvl_requests_private.tickets set claimed=true
    where ticket=digest and not claimed and created_at>clock_timestamp()-interval '90 seconds'
      and kvl_requests_private.allowed(actor) returning 1
  ) select exists(select from used)
$$;
revoke all on all functions in schema kvl_requests_private from public, anon, authenticated;
