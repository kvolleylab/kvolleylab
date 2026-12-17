-- Private connection only. Keep the portal closed until the public export is retired.
create schema kvl_portal;
revoke all on schema kvl_portal from public, anon, authenticated;
create table kvl_portal.players (
 id text primary key, name text not null, team text, position text, height integer,
 nationality text, domestic_reviewed boolean not null default false,
 vleague_reviewed boolean not null default false,
 check (not domestic_reviewed or nationality is not distinct from 'KOR'),
 check (not vleague_reviewed or (team is not null and nationality is not null and nationality ~ '^[A-Z]{3}$'))
);
create table kvl_portal.tickets (
 id bigint generated always as identity primary key,
 owner_id uuid not null references auth.users(id) on delete cascade,
 category text not null, subject text not null, body text not null,
 state text not null default 'new' check(state in ('new','review','done','spam')),
 reply text not null default '', memo text not null default '',
 created timestamptz not null default now(), updated timestamptz not null default now()
);
create index on kvl_portal.tickets(owner_id,created desc);
create table kvl_portal.blocks (
 owner_id uuid primary key references auth.users(id) on delete cascade, until_at timestamptz not null
);
create table kvl_portal.history (
 ticket bigint references kvl_portal.tickets on delete cascade,
 actor uuid references auth.users on delete set null, action text not null,
 at_time timestamptz not null default now()
);
alter table kvl_portal.players enable row level security;
alter table kvl_portal.tickets enable row level security;
alter table kvl_portal.blocks enable row level security;
alter table kvl_portal.history enable row level security;
revoke all on all tables in schema kvl_portal from public,anon,authenticated;

create function kvl_portal.handle(uid uuid, p jsonb, enroll boolean default false)
returns jsonb language plpgsql security invoker set search_path=pg_catalog,kvl_portal as $$
declare
 admin_ok boolean;
 op text := p->>'action';
 kind text := p->>'category';
 title text := btrim(p->>'subject');
 detail text := btrim(p->>'body');
 term text := btrim(coalesce(p->>'q',''));
 target uuid;
 tid bigint;
 items jsonb;
 duration text := p->>'block';
begin
 if uid is null then return '"login"'::jsonb; end if;
 select exists(select from kvl_admin_private.admin_accounts where user_id=uid and active) into admin_ok;
 if not admin_ok then
   if op='join' and enroll and not exists(select from kvl_admin_private.admin_accounts where user_id=uid) then
     insert into kvl_members_private.member_accounts(user_id,active,status)
       values(uid,true,'active') on conflict(user_id) do nothing;
   end if;
   if not exists(select from kvl_members_private.member_accounts where user_id=uid and active and status='active')
     then return '"denied"'::jsonb; end if;
 end if;
 if op in ('join','status') then return jsonb_build_object('admin',admin_ok); end if;
 if op='players' then
   if length(term)>60 then return '"invalid"'::jsonb; end if;
   select jsonb_agg(x) into items from (
     select id,name,team,position,height,nationality from players
     where (admin_ok or (domestic_reviewed and nationality='KOR') or vleague_reviewed)
       and (term='' or strpos(lower(name),lower(term))>0 or strpos(lower(team),lower(term))>0)
     order by name,id limit 100
   ) x;
 elsif op='submit' then
   if kind is null or kind not in ('profile','add','score','league','source','bug','idea','other')
     or coalesce(length(title),0) not between 1 and 100 or coalesce(length(detail),0) not between 5 and 2000
     or title !~ '[^[:space:]]' or detail !~ '[^[:space:]]' then return '"invalid"'::jsonb; end if;
   perform pg_advisory_xact_lock(hashtextextended(uid::text,0));
   if exists(select from blocks where owner_id=uid and until_at>now()) then return '"blocked"'::jsonb; end if;
   if exists(select from tickets where owner_id=uid and created>=now()-interval '7 days'
     and regexp_replace(lower(body),'[[:space:][:punct:]]','','g')=regexp_replace(lower(detail),'[[:space:][:punct:]]','','g'))
     then return '"duplicate"'::jsonb; end if;
   if (select count(*) from tickets where owner_id=uid and created >= date_trunc('day',now(),'Asia/Seoul'))>=3
     then return '"daily"'::jsonb; end if;
   if exists(select from tickets where owner_id=uid and created>now()-interval '10 minutes')
     then return '"wait"'::jsonb; end if;
   insert into tickets(owner_id,category,subject,body) values(uid,kind,title,detail) returning id into tid;
   insert into history(ticket,actor,action) values(tid,uid,'new');
   return jsonb_build_object('id',tid);
 elsif op='list' or (admin_ok and op='inbox') then
   select jsonb_agg(x) into items from (
    select t.id,category,subject,body,created,updated,reply,
      case when state='spam' and op='list' then 'done' else state end as state,
      case when op='inbox' then memo end as memo,
      case when op='inbox' then owner_id end as author,
      case when op='inbox' then (select until_at from blocks b where b.owner_id=t.owner_id) end as blocked_until
    from tickets t where (op='inbox' or owner_id=uid)
      and (p->>'before' is null or t.id<(p->>'before')::bigint)
    order by t.id desc limit 30
   ) x;
 elsif admin_ok and op='manage' then
   tid:=(p->>'id')::bigint;
   select owner_id into target from tickets where id=tid for update;
   if target is null or (p->>'state') is null or p->>'state' not in ('new','review','done','spam')
     or length(p->>'reply')>2000 or length(p->>'memo')>2000 then return '"invalid"'::jsonb; end if;
   if duration is not null and duration<>'' then
     if duration not in ('7','30','forever','lift') or target=uid then return '"invalid"'::jsonb; end if;
     perform pg_advisory_xact_lock(hashtextextended(target::text,0));
     if duration='lift' then delete from blocks where owner_id=target;
     else
       insert into blocks values(target,case when duration='forever' then 'infinity'::timestamptz else now()+duration::integer*interval '1 day' end)
         on conflict(owner_id) do update set until_at=excluded.until_at;
     end if;
   end if;
   update tickets set state=p->>'state',reply=coalesce(p->>'reply',''),memo=coalesce(p->>'memo',''),updated=now() where id=tid;
   insert into history(ticket,actor,action) values(tid,uid,concat(p->>'state',' ',duration));
   return '{"ok":true}'::jsonb;
 else return '"denied"'::jsonb;
 end if;
 return jsonb_build_object('items',coalesce(items,'[]'::jsonb));
end $$;
revoke all on function kvl_portal.handle(uuid,jsonb,boolean) from public,anon,authenticated;
