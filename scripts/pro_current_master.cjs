'use strict';
const {build,clubs} = require('../assets/js/kvl-pro-current-master-v1.js');
// Replay only JSON data from an exact revision, never historical executable code.
const revision = process.argv[2];
function data(file) {
  if (!revision) return require('../data/'+file);
  if (!/^[a-f0-9]{40}$/.test(revision)) throw Error('Expected exact revision');
  return JSON.parse(require('node:child_process').execFileSync('git',
    ['show',revision+':data/'+file],{cwd:__dirname,maxBuffer:32*1024*1024,encoding:'utf8'}));
}
const league = data('team-rosters/v-league/index.json');
const season = league.seasons.find(s => s.season === league.currentSeason);
if (season?.season !== '2026-27' || season.frozen || season.status !== 'active' ||
    ['men','women'].some(g => season[g] !== 'data/competitions/v-league-'+g+'-2026-27/rosters.json'))
  throw Error('Unverified season or roster paths');
const api = require('../assets/js/kvl-vleague-draft-bridge-v1.js');
const bridge = data('kovo/official-notices/2026-27/draft_registration_bridge.json');
const {links} = data('national/player_id_links_v1.json');
const source = ['229_v2','school_v1','international_v1','pro_vleague_2026_27_v1']
  .flatMap(key => data('master/player_master_'+key+'.json'));
const [men,women] = ['men','women'].map(g => data('competitions/v-league-'+g+'-2026-27/rosters.json'));
if (!api.validBridge(bridge) || !links.length) throw Error('Missing identity registry');
const rookies = api.activeProfiles(source,bridge,men,women);
const players = source.filter(p => !rookies.some(r => p.system.player_id === r.system.player_id)).concat(rookies);
const {rows} = build(players,men,women,links,rookies,bridge);
const result = {};
for (const [gender,data] of Object.entries({M:men,W:women})) {
  if (Object.keys(data).length !== 7 || Object.keys(clubs[gender]).some(code => !data[code]?.players?.length))
    throw Error('Incomplete league');
  result[gender] = rows.filter(x => x.gender === gender).map(x => {
    const {team,q,position,registration,source,playerId,reason,rookie} = x;
    return ['2026-27',team,q.number,q.name,position,x.birth || q.dob,playerId,reason || (x.student || rookie?'신인 연결':playerId==='KVL-P-001775'?'연결 · KOVO 생일 표기':'연결'),
      registration,source,x.profilePath && 'https://kvolleylab.com/'+x.profilePath]
      .map(v => String(v ?? ''));
  });
}
process.stdout.write(JSON.stringify(result));
