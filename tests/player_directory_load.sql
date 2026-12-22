-- Runs after the migration and the synthetic account tests in the same disposable cluster.
truncate kvl_directory_private.players;
\i :fixture
\i :fixture
do $$ begin
  assert (select count(*) from kvl_directory_private.players)=3;
  assert (select count(*) from kvl_directory_private.players where name='선수,"가"' and english='Test''s name')=3;
end $$;
