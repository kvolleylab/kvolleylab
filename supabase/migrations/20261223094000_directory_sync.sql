-- No new grants. A single transaction checks the complete snapshot before updating.
begin;
create table kvl_directory_private.sync_state(
  singleton boolean primary key default true check(singleton),
  last_run bigint not null default 0,
  last_sha text,
  checked_at timestamptz,
  changed integer
);
alter table kvl_directory_private.sync_state enable row level security;
revoke all on kvl_directory_private.sync_state from public, anon, authenticated, service_role;
insert into kvl_directory_private.sync_state default values;

create function kvl_directory_private.sync_directory(snapshot jsonb, revision text, run_number bigint, dry_run boolean)
returns integer language plpgsql security invoker set search_path='' as $$
declare
  last_number bigint;
  old_count integer;
  changed_count integer;
  changed_actual integer;
begin
  if revision is null or revision !~ '^[a-f0-9]{40}$' or run_number is null or run_number<1
    or dry_run is null or snapshot is null or jsonb_typeof(snapshot)<>'array'
    then raise exception 'Invalid sync request'; end if;
  perform pg_advisory_xact_lock(103521,1);
  select last_run into strict last_number from kvl_directory_private.sync_state where singleton for update;
  if run_number<=last_number then raise exception 'Stale sync'; end if;
  select count(*) into old_count from kvl_directory_private.players;
  if old_count=0 or jsonb_array_length(snapshot)<>old_count then raise exception 'Review player count'; end if;
  create temporary table incoming (like kvl_directory_private.players including all) on commit drop;
  insert into pg_temp.incoming select * from jsonb_populate_recordset(null::kvl_directory_private.players,snapshot);
  if exists(select from kvl_directory_private.players p left join pg_temp.incoming n using(id)
    where n.id is null or (p.scope,p.name,p.gender,p.nationality) is distinct from (n.scope,n.name,n.gender,n.nationality))
    then raise exception 'Review identities or scope'; end if;
  select count(*) into changed_count from kvl_directory_private.players p join pg_temp.incoming n using(id)
    where to_jsonb(p)<>to_jsonb(n);
  if changed_count>50 then raise exception 'Review bulk change'; end if;
  if not dry_run then
    update kvl_directory_private.players p set
      english=n.english,level=n.level,team=n.team,position=n.position,jersey=n.jersey,season=n.season
    from pg_temp.incoming n where p.id=n.id and to_jsonb(p)<>to_jsonb(n);
    get diagnostics changed_actual=row_count;
    if changed_actual<>changed_count then raise exception 'Concurrent modification'; end if;
    update kvl_directory_private.sync_state set last_run=run_number,last_sha=revision,
      checked_at=clock_timestamp(),changed=changed_count where singleton;
  end if;
  drop table pg_temp.incoming;
  return changed_count;
end $$;
revoke all on function kvl_directory_private.sync_directory(jsonb,text,bigint,boolean) from public,anon,authenticated,service_role;
commit;
