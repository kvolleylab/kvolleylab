'use strict';
// Run trusted application code against an isolated data checkout. No remote fetches.
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const root = path.resolve(__dirname,'..');
async function catalog(dir=root) {
  const data = fs.realpathSync(path.join(dir,'data'));
  const read = file => {
    const p = fs.realpathSync(path.resolve(dir,file));
    if (!p.startsWith(data+path.sep) || !/\.(json|b64)$/.test(p)) throw Error('Invalid input');
    return fs.readFileSync(p,'utf8');
  };
  const failed = new Set();
  const box = vm.createContext({
    document:{querySelector:s=>s==='[data-player-workspace]'?{}:null}, location:{search:''},
    URLSearchParams, Response, Blob, DecompressionStream, atob, structuredClone,
    fetch:async url=>{
      try {
        if (url==='data/master/player_master_school_v1.json') throw Error('Legacy fallback');
        return new Response(read(url.split('?')[0]));
      } catch(e) {failed.add(url);throw e}
    }
  });
  box.window=box;
  let projected;
  for(const name of ['player-school-master-v2','player-school-master-compat-v2',
    'player-id-collision-quarantine-v1','kvl-pro-current-master-v1','kvl-vleague-draft-bridge-v1','player-search-v2']){
    if(name==='player-search-v2'){
      const build=box.KVLProCurrentMasterV1.build;
      box.KVLProCurrentMasterV1.build=(...args)=>projected=build(...args);
    }
    vm.runInContext(fs.readFileSync(path.join(root,'assets/js',name+'.js'),'utf8'),box,{filename:name});
  }
  const players=await box.KVLPlayerCatalogReady;
  if(failed.size)throw Error('Incomplete source data');
  const json=file=>JSON.parse(read('data/'+file+'.json'));
  const international=json('master/player_master_international_v1');
  if (!projected) throw Error('Missing roster projection');
  return {players,international,rows:projected.rows,proMaster:json('master/player_master_pro_vleague_2026_27_v1')};
}
function directory({players,international,rows,proMaster}){
  const active=new Map(rows.map(q=>[q.playerId,q]));
  const league=new Set(proMaster.filter(p=>p.system.data_scope==='domestic' &&
    p.current_roster?.season==='2026-27' && p.source_ref?.file?.includes('v-league-')).map(p=>p.system.player_id));
  const restricted=new Set(international.map(p=>p.system.player_id));
  const seen=new Set();
  const result=players.map(p=>{
    const id=p.playerId;
    if(!/^KVL-[PI]-[0-9]{6}$/.test(id)||seen.has(id)||!p.nameKo)throw Error('Invalid identity');
    seen.add(id);
    const intl=restricted.has(id);
    if(intl!==id.startsWith('KVL-I-') || intl!==(p.level==='international'))throw Error('Conflicting scope');
    const q=active.get(id);
    if(q&&(q.reason||q.q.name!==p.nameKo||q.gender!==p.gender||p.level!=='professional'))
      throw Error('Unverified registration');
    const pro=p.level==='professional';
    if(pro&&!q&&!league.has(id))throw Error('Missing league evidence');
    if(!intl&&!pro&&(!['university','high_school','middle_school','national'].includes(p.level)||
        (p.nationality && p.nationality!=='KOR')))throw Error('Unknown scope');
    const scope=intl?'international':pro?'vleague':'domestic';
    const row={id,scope,name:p.nameKo,english:p.nameEn,gender:p.gender,level:p.level,
      team:p.clubTeam||p.school||p.team||'',position:p.position,jersey:String(p.jersey??''),
      season:p.season,nationality:p.nationality};
    if(Object.values(row).some(x=>typeof x!=='string'||x.length>100||/[\x00-\x1f]/.test(x)))
      throw Error('Invalid field');
    return row;
  });
  if(active.size!==rows.length||active.has(undefined)||[...active.keys()].some(id=>!seen.has(id))||
     restricted.size!==international.length||[...restricted].some(id=>!seen.has(id)))
    throw Error('Incomplete mapping');
  return result;
}
function summary(records){
  const counts={};
  for(const p of records)counts[p.scope]=(counts[p.scope]||0)+1;
  return counts;
}
module.exports={catalog,directory,summary};
if(require.main===module)catalog(process.argv[2]).then(input=>{
  const records=directory(input);
  console.log(JSON.stringify({players:records.length,registrations:input.rows.length,...summary(records)}));
}).catch(()=>{console.error('Directory verification failed');process.exitCode=1});
