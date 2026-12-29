(()=>{
'use strict';
function style(){if(document.getElementById('kvlAdminAccessStyle'))return;const s=document.createElement('style');s.id='kvlAdminAccessStyle';s.textContent='.kvl-admin-entry{position:fixed;right:16px;bottom:16px;z-index:9999}.kvl-admin-entry button{border:1px solid rgba(23,54,93,.18);border-radius:999px;padding:8px 11px;background:rgba(255,255,255,.92);color:#64748b;font:700 11px Arial,sans-serif;box-shadow:0 6px 18px rgba(15,23,42,.12);cursor:pointer}.kvl-admin-panel{position:fixed;right:16px;bottom:58px;z-index:10000;width:min(320px,calc(100vw - 32px));padding:16px;border:1px solid #dbe2ea;border-radius:16px;background:#fff;box-shadow:0 18px 45px rgba(15,23,42,.18)}.kvl-admin-panel h3{margin:0 0 6px;color:#17365d;font:900 17px Arial,sans-serif}.kvl-admin-panel p{margin:0 0 12px;color:#64748b;font:12px/1.55 Arial,sans-serif}.kvl-admin-panel a,.kvl-admin-panel button{display:block;width:100%;margin-top:8px;padding:10px 12px;border:0;border-radius:10px;text-align:center;text-decoration:none;font:900 12px Arial,sans-serif;cursor:pointer}.kvl-admin-panel a{background:#17365d;color:#fff}.kvl-admin-panel button{background:#eef2f7;color:#17365d}';document.head.appendChild(s);}
function panel(){document.querySelector('.kvl-admin-panel')?.remove();const p=document.createElement('div');p.className='kvl-admin-panel';p.innerHTML='<h3>관리자 도구</h3><p>내부 테스트와 데이터 검수용 메뉴입니다.</p><a href="v-league-draft.html?admin=1">드래프트 입력 · 저장소 관리자 인증</a><a href="tournament-engine-test.html">대회 시뮬레이터 테스트</a><button type="button" data-kvl-auth-logout>로그아웃</button>';document.body.appendChild(p);}
function isAdmin(){
 const session=window.KVLMemberSession;
 return session?.authenticated && session.access===true && session.role==='admin';
}
function update(){
 if(!isAdmin()){
   document.querySelector('.kvl-admin-entry')?.remove();
   document.querySelector('.kvl-admin-panel')?.remove();
   return;
 }
 if(document.querySelector('.kvl-admin-entry'))return;
 style();
 const wrap=document.createElement('div');
 wrap.className='kvl-admin-entry';
 wrap.innerHTML='<button type="button" aria-label="관리자 도구 열기">관리자</button>';
 wrap.querySelector('button').addEventListener('click',()=>{if(isAdmin())panel()});
 document.body.appendChild(wrap);
}
window.addEventListener('kvl:member-session',update);
update();
})();
