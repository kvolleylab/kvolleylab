import {supabase} from './kvl-supabase-browser-v1.mjs?v=20261124-auth-singleton-v1';

const CONFIG_URL='data/member-access-v1.json';
const path=(location.pathname.split('/').pop()||'index.html').toLowerCase();

function addStyle(){
  if(document.getElementById('kvlMemberGateStyle'))return;
  const style=document.createElement('style');style.id='kvlMemberGateStyle';
  style.textContent=`
    .kvl-member-gate{position:fixed;inset:0;z-index:2147483647;background:#08192b;display:grid;place-items:center;padding:20px}
    body:has(>.kvl-member-gate)>:not(.kvl-member-gate){visibility:hidden!important}
    .kvl-member-gate-card{width:min(460px,100%);background:#fff;border:1px solid #d9e2ea;border-radius:18px;padding:28px;box-shadow:0 28px 90px rgba(0,0,0,.28);font-family:Pretendard,Arial,sans-serif;color:#17304d}
    .kvl-member-gate-card small{display:inline-block;color:#9b7417;font-weight:900;letter-spacing:.09em;font-size:10px}
    .kvl-member-gate-card h2{margin:9px 0 8px;color:#0b2239;font-size:27px;letter-spacing:-.04em}
    .kvl-member-gate-card p{margin:0;color:#6f8091;line-height:1.65;font-size:13px}
    .kvl-member-gate-actions{display:grid;gap:8px;margin-top:20px}
    .kvl-member-gate-actions a{display:flex;align-items:center;justify-content:center;min-height:44px;border-radius:10px;text-decoration:none;font-weight:900;font-size:13px}
    .kvl-member-gate-login{background:#143d6b;color:#fff}.kvl-member-gate-home{border:1px solid #ccd7e1;color:#31506d;background:#fff}
    .kvl-member-gate-state{margin-top:12px;color:#8b99a7;font-size:11px}
  `;
  document.head.appendChild(style);
}
function showGate(){
  if(document.querySelector('.kvl-member-gate'))return;
  addStyle();
  const box=document.createElement('div');
  box.className='kvl-member-gate';
  box.setAttribute('role','dialog');
  box.setAttribute('aria-modal','true');
  box.innerHTML=`<div class="kvl-member-gate-card">
    <h2>관리자 전용 메뉴입니다</h2>
    <div class="kvl-member-gate-actions"><a class="kvl-member-gate-home" href="index.html">홈으로</a></div>
  </div>`;
  document.body.appendChild(box);
  box.querySelector('a').focus();
  document.documentElement.dataset.memberAccess='blocked';
  delete window.KVLMemberAccess;
}
async function init(){
  // Tools stay admin-only independently of the player membership rollout.
  const tool=['simulator.html','danyang-qualification-calculator.html','pamphlet-archive.html'].includes(path);
  let preview=false;
  if(!tool){
    // Keep known private pages blocked if configuration is unavailable.
    const fallback=['players.html','player.html','player-search.html','player-profile.html',
      'growth-timeline.html','teams.html','university-teams.html','university-team.html',
      'draft-hub.html','player-compare.html','player-cohort.html','records.html','team-detail.html'];
    if(fallback.includes(path))showGate();
    let config={protectedPaths:fallback,enabled:true};
    try{
      const r=await fetch(CONFIG_URL,{cache:'no-store'});
      if(r.ok){
        const remote=await r.json();
        if(Array.isArray(remote.protectedPaths)&&typeof remote.enabled==='boolean')config=remote;
      }
    }catch{}
    preview=config.previewParam&&new URLSearchParams(location.search).get(config.previewParam)==='1';
    if(!config.protectedPaths.map(x=>x.toLowerCase()).includes(path)||(!config.enabled&&!preview)){
      document.querySelector('.kvl-member-gate')?.remove();
      delete document.documentElement.dataset.memberAccess;
      return;
    }
  }
  document.documentElement.dataset.memberGateMode=preview?'preview':'live';
  function check(){
    const session=window.KVLMemberSession;
    if(!session?.authenticated||session.access!==true||session.role!=='admin'){
      showGate();
      return;
    }
    document.querySelector('.kvl-member-gate')?.remove();
    document.documentElement.dataset.memberAccess='admin';
    window.KVLMemberAccess=Object.freeze({authenticated:true,role:'admin',accountStatus:'active'});
  }
  supabase.auth.onAuthStateChange(event=>{if(event==='SIGNED_OUT')showGate()});
  window.addEventListener('kvl:member-session',check);
  check();
}
void init();
