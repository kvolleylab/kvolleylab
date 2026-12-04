export function worldCupTarget(href){
 const from=new URL(href),gender=from.searchParams.get('gender')==='women'||from.hash==='#womenPanel'?'women':'men';
 const target=new URL('competition-engine.html',from);
 target.searchParams.set('competition','fivb-world-cup-2027-'+gender);
 const aliases={'#wc-overview':'overview','#wc-qualification':'overview','#wc-teams':'rosters','#wc-groups':'groups','#wc-schedule':'schedule','#wc-sources':'resources'};
 const requested=from.searchParams.get('view');
 target.searchParams.set('view',['overview','schedule','groups','knockout','rosters','resources','team'].includes(requested)?requested:aliases[from.hash]||'overview');
 const team=from.searchParams.get('team');if(/^[A-Z]{3}$/.test(team||''))target.searchParams.set('team',team);
 return target.href;
}
if(typeof window!=='undefined')window.location.replace(worldCupTarget(window.location.href));
