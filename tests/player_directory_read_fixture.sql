\ir ../supabase/migrations/20261223160000_directory_read.sql
\ir ../supabase/migrations/20261230090000_extended_directory_read.sql
create temporary table fixture_read(data text);
\copy fixture_read from pstdin
select kvl_directory_private.refresh_resources(convert_from(decode(data,'base64'),'UTF8')::jsonb,
 (select last_sha from kvl_directory_private.sync_state),true) from fixture_read;
do $$begin assert not exists(select from kvl_directory_private.resources); end $$;
select kvl_directory_private.refresh_resources(convert_from(decode(data,'base64'),'UTF8')::jsonb,
 (select last_sha from kvl_directory_private.sync_state),false) from fixture_read;
\ir player_directory_read.sql
