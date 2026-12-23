-- Run in the disposable test database after the three-record import.
\ir ../supabase/migrations/20261223094000_directory_sync.sql
do $$
declare
  original jsonb;
  edited jsonb;
  candidate jsonb;
  rev text=repeat('a',40);
  principal text;
begin
  foreach principal in array array['anon','authenticated','service_role'] loop
    assert not has_function_privilege(principal,'kvl_directory_private.sync_directory(jsonb,text,bigint,boolean)','execute');
    assert not has_table_privilege(principal,'kvl_directory_private.sync_state','select');
  end loop;
  select jsonb_agg(p order by id) into original from kvl_directory_private.players p;
  edited=jsonb_set(original,'{2,team}','"새구단"');
  assert kvl_directory_private.sync_directory(edited,rev,1,true)=1;
  assert (select last_run from kvl_directory_private.sync_state)=0;
  assert not exists(select from kvl_directory_private.players where team='새구단');
  assert kvl_directory_private.sync_directory(edited,rev,2,false)=1;
  assert kvl_directory_private.sync_directory(edited,rev,3,false)=0;
  assert (select count(*) from kvl_directory_private.players where team='새구단')=1;
  foreach candidate in array array[edited-0, edited||(edited->0),
      jsonb_set(edited,'{1}',edited->2), jsonb_set(edited,'{2,id}','"KVL-P-999999"'),
      jsonb_set(edited,'{0,scope}','"domestic"'), jsonb_set(edited,'{1,name}','"수정"'),
      jsonb_set(edited,'{2,nationality}','"JPN"'),jsonb_set(edited,'{1,gender}','"W"')] loop
    begin
      perform kvl_directory_private.sync_directory(candidate,rev,4,false);
      assert false,'unsafe update accepted';
    exception when raise_exception or integrity_constraint_violation then null; end;
  end loop;
  begin
    perform kvl_directory_private.sync_directory(original,rev,2,false);
    assert false,'stale update accepted';
  exception when raise_exception then null; end;
  assert (select last_run from kvl_directory_private.sync_state)=3;
  assert (select jsonb_agg(p order by id) from kvl_directory_private.players p)=edited;
  insert into kvl_directory_private.players select 'KVL-P-'||lpad(i::text,6,'0'),'domestic','시험','','M','university','팀','S','1','2026','KOR' from generate_series(101,151) i;
  select jsonb_agg(to_jsonb(p)||'{"team":"변경"}'::jsonb) into candidate from kvl_directory_private.players p;
  begin
    perform kvl_directory_private.sync_directory(candidate,rev,5,false);
    assert false,'bulk update accepted';
  exception when raise_exception then null; end;
  assert (select last_run from kvl_directory_private.sync_state)=3;
end $$;
