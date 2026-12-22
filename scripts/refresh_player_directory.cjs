'use strict';
// Private runner only. Default is a dry run, no player records on stdout or disk.
const {catalog,directory,summary}=require('./player_directory.cjs');
const {spawnSync}=require('node:child_process');
function plan(input,expected){
  const players=directory(input);
  const {domestic,vleague,international}=summary(players);
  const counts=[domestic,vleague,international,input.rows.length].join('/');
  if(!domestic||!vleague||!international||!input.rows.length||counts!==expected)
    throw Error('Review required for changed counts');
  const cols='id,scope,name,english,gender,level,team,position,jersey,season,nationality';
  const csv=players.map(p=>cols.split(',').map(key=>'"'+p[key].replaceAll('"','""')+'"').join(',')).join('\n');
  // COPY is quoted, one line per row. No arbitrary identifiers or file paths.
  return `begin;
set local lock_timeout='5s';
set local statement_timeout='30s';
select pg_advisory_xact_lock(103521, 1);
create temporary table stage (like kvl_directory_private.players including all) on commit drop;
\\copy stage (${cols}) from stdin with (format csv)
${csv}
\\.
do $$ begin
  if (select count(*) from stage) <> ${players.length} or exists (
    select 1 from kvl_directory_private.players p left join stage s using(id)
    where s.id is null or (p.scope='international' and s.scope<>'international')
  ) then raise exception 'Directory review required'; end if;
end $$;
delete from kvl_directory_private.players;
insert into kvl_directory_private.players (${cols}) select ${cols} from stage;
commit;
`;
}
module.exports={plan};
if(require.main===module)(async()=>{
  const [dir,counts,action]=process.argv.slice(2);
  if(!dir||!counts||!['--check','--apply'].includes(action))throw Error();
  const input=await catalog(dir);
  const inputSql=plan(input,counts);
  if(action==='--apply'){
    if(!process.env.PGHOST||!process.env.KVL_EXPECTED_DATABASE||process.env.PGSERVICE)throw Error();
    const db=process.env.KVL_EXPECTED_DATABASE;
    if(!/^[a-zA-Z0-9_.-]+@[a-zA-Z0-9_.-]+$/.test(db) ||
       process.env.PGHOST!==process.env.KVL_EXPECTED_HOST || process.env.PGHOSTADDR ||
       process.env.PGSSLMODE!=='verify-full')throw Error();
    const guard=`select 1 / (((current_database() || '@' || current_user) = '${db}')::int);\n`;
    const run=spawnSync('psql',['-X','-q','-v','ON_ERROR_STOP=1'],{
      input:guard+inputSql,stdio:['pipe','ignore','ignore'],timeout:60000});
    if(run.status!==0)throw Error();
  }
  console.log(action,counts);
})().catch(()=>{console.error('Directory refresh unsuccessful. Check target and reviewed inputs.');process.exitCode=1});
