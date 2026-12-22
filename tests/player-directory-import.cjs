// Feed only artificial records into the disposable PostgreSQL instance.
const {plan}=require('../scripts/refresh_player_directory.cjs');
const players=['university','professional','international'].map((level,i)=>({
  playerId:['KVL-P-000001','KVL-P-000002','KVL-I-000003'][i],
  level,gender:'M',nameKo:'선수,"가"',nameEn:"Test's name",season:'2026-27',
  nationality:i?'CUB':'KOR',position:'S',team:'시험',jersey:i
}));
const rows=[{playerId:players[1].playerId,gender:'M',q:{name:players[1].nameKo}}];
const international=[{system:{player_id:players[2].playerId}}];
process.stdout.write(plan({players,rows,international,proMaster:[]},'1/1/1/1'));
