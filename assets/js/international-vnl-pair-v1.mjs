// VNL category only. Reuses university rank-card geometry and trophy skin.
function esc(value){return String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
const trophy=n=>n===4?'<span class="fourth">4</span>':`<span class="dv2-trophy trophy-${n}" aria-hidden="true"><svg viewBox="0 0 28 30"><path class="trophy-handles" d="M7 5H3v4c0 4 2 6 6 6M21 5h4v4c0 4-2 6-6 6"/><path class="trophy-cup" d="M7 3h14v8c0 5-3.1 8-7 8s-7-3-7-8V3Z"/><path class="trophy-shine" d="M10 6v5c0 2 .7 3.6 2 4.5"/><path class="trophy-stem" d="M12 18h4v6h-4z"/><path class="trophy-base" d="M9 24h10l2 3H7z"/></svg></span>`;
function vnlPairs(items, today) {
  const groups = new Map();
  for (const entry of items) {
    const item = entry.item;
    if (item.family !== 'vnl' || !['men','women'].includes(item.gender)) continue;
    const year = Number(item.year || String(item.startDate || item.endDate || '').slice(0,4));
    if (!Number.isInteger(year) || year < 1900 || year > 2100) continue;
    if (!groups.has(year)) groups.set(year,{year,men:null,women:null});
    const group = groups.get(year);
    // An ambiguous duplicate is not a license to pick one result silently.
    if (group[item.gender] !== null) group[item.gender] = {duplicate:true};
    else group[item.gender] = entry;
  }
  return [...groups.values()].sort((a,b)=>b.year-a.year).map(group=>({...group,today}));
}
function vnlRankRows(entry,today) {
  if (!entry || entry.duplicate || !entry.item.endDate || entry.item.endDate >= today || entry.detail?.status !== 'completed') return [];
  const detail = entry.detail;
  const source = Array.isArray(detail.finalRanking) ? detail.finalRanking : [];
  const rows = source.filter(row=>Number.isInteger(row.rank)&&row.rank>=1&&row.rank<=4&&typeof row.team==='string'&&row.team.trim()).slice().sort((a,b)=>a.rank-b.rank);
  if (rows.length!==4 || new Set(rows.map(row=>row.rank)).size!==4 || new Set(rows.map(row=>row.team.trim())).size!==4) return [];
  return rows.map(row=>({rank:row.rank,team:row.team.trim(),flag:/^https:\/\/flagcdn\.com\/w80\/[a-z]{2}\.png$/.test(row.flag||'')?row.flag:''}));
}
function vnlRankMessage(entry,today) {
  if(!entry||entry.duplicate)return '대회 정보 확인 중';
  if(entry.item.startDate>today)return '대회 종료 후 표시';
  if(entry.item.endDate>=today)return '대회 진행 중 · 최종순위 미확정';
  return '최종순위 확인 중';
}
function safePhoto(source) {
  if (/^url\("data:image\/(?:webp|png|jpeg);base64,[A-Za-z0-9+/=]+"\)$/.test(source?.imageCss||''))return source.imageCss;
  if (/^\/?assets\/[A-Za-z0-9_./-]+\.(?:webp|png|jpe?g|svg)(?:\?v=[A-Za-z0-9_-]+)?$/.test(source?.image||''))return 'url("'+source.image+'")';
  return 'none';
}
function renderVnlPair(group){
  const el=document.createElement('div');el.className='university-years-hub vnl-paired-card';el.dataset.vnlYear=String(group.year);
  const genders=['men','women'];
  const label=sex=>sex==='men'?'남자부':'여자부';
  const valid=sex=>group[sex]&&!group[sex].duplicate?group[sex]:null;
  const entries=genders.map(valid).filter(Boolean);
  const phases=entries.map(e=>e.item.startDate>group.today?'upcoming':e.item.endDate<group.today&&e.detail?.status==='completed'?'completed':e.item.startDate<=group.today&&e.item.endDate>=group.today?'active':'unknown');
  const status=entries.length===2&&phases.every(p=>p==='completed')?'대회 종료':phases.length&&phases.every(p=>p==='upcoming')?'대회 예정':phases.includes('active')?'대회 진행 중':'대회 정보 확인 중';
  const metadata=sex=>{
    const e=valid(sex);if(!e)return `<div class="vnl-division-meta ${sex}"><strong>${label(sex)}</strong><span>일정·개최지 확인 중</span></div>`;
    const c=e.item.card||{};
    const date=c.dateLabel||[e.item.startDate,e.item.endDate].filter(Boolean).join(' ~ ');
    const location=e.detail?.venueLabel||c.locationLabel||e.item.location||'개최지 확인 중';
    return `<div class="vnl-division-meta ${sex}"><strong>${label(sex)}</strong><span>${esc(date.replaceAll('-','.'))}</span><span>${esc(location)}</span></div>`;
  };
  const route=(entry,view)=>{const value=entry?.item.href||'';if(!/^competition-engine\.html\?competition=vnl-(?:men|women)-\d{4}$/.test(value))return '';return value+(view?'&view='+view:'');};
  const action=sex=>{const e=valid(sex),href=route(e);return href?`<a class="cta ${sex}" href="${esc(href)}" aria-label="${group.year} VNL ${label(sex)} 보기">${label(sex)} <span aria-hidden="true">↗</span></a>`:'';};
  const panel=sex=>{
    const e=valid(sex),rows=vnlRankRows(e,group.today),href=route(e,'knockout'),title=label(sex)+' 최종순위';
    const body=rows.length?rows.map(row=>`<div class="rank-row"><span class="trophy">${trophy(row.rank)}</span><span class="rank-label">${row.rank}위</span><span class="team" title="${esc(row.team)}">${row.flag?`<img class="vnl-rank-flag" src="${esc(row.flag)}" alt="" loading="lazy">`:''}<span>${esc(row.team)}</span></span></div>`).join(''):`<div class="rank-empty">${esc(vnlRankMessage(e,group.today))}</div>`;
    const tag=href?'a':'section';
    return `<${tag} class="rank-card ${sex}" ${href?`href="${esc(href)}"`:''} aria-label="${esc(group.year+' VNL '+title)}"><div class="rank-head"><strong>${title}</strong>${href?'<small aria-hidden="true">↗</small>':''}</div><div class="rank-body">${body}</div></${tag}>`;
  };
  el.innerHTML=`<article class="tournament vnl-tournament"><div class="tourney-info"><div class="tourney-labels"><span class="type-badge">VNL</span><span class="status-badge">${esc(status)}</span></div><h3>${group.year} VNL</h3>${metadata('men')}${metadata('women')}<div class="gender-links">${action('men')}${action('women')}</div></div>${panel('men')}${panel('women')}</article>`;
  const photo=entries.map(e=>safePhoto(e.photo)).find(p=>p!=='none')||'none';
  el.querySelector('.tournament').style.setProperty('--photo',photo);
  el.querySelector('.tournament').style.setProperty('--mobile-pos','right center');
  return el;
}
export {vnlPairs,vnlRankRows,vnlRankMessage,renderVnlPair};
