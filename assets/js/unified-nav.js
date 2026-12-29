(()=>{
  // Legacy headers and match correction links also point at the request form.
  const adminStyle=document.createElement('style');
  adminStyle.textContent=`
    html:not([data-kvl-auth="admin"]) :is(
      a[href*="forms.gle/MFNYhJX6Bq5zeNmp8"],.md-source-grid>div:has(a[href*="forms.gle"]),
      header nav a:is([href="players.html"],[href="player-search.html"],[href="domestic-db.html"],[href="simulator.html"],[href="pamphlet-archive.html"])
    ){display:none!important}
  `;
  document.head.appendChild(adminStyle);
  if(!document.querySelector('script[src*="member-session-v1.mjs"]')){const memberSession=document.createElement('script');memberSession.type='module';memberSession.src='assets/js/member-session-v1.mjs?v=20261124-auth-singleton-v1&menu=20261229';document.head.appendChild(memberSession)}
  if(!document.querySelector('script[src*="member-access-gate-v1.mjs"]')){const memberGate=document.createElement('script');memberGate.type='module';memberGate.src='assets/js/member-access-gate-v1.mjs?v=20261124-auth-singleton-v1&menu=20261229';document.head.appendChild(memberGate)}
  // Only the two reviewed public pages may keep their static search metadata.
  const PRIVATE_REVIEW_MODE=!['/','/index.html','/competition-calendar.html'].includes(location.pathname);
  if(!document.querySelector('link[rel~="icon"]')){
    const iconLink=document.createElement('link');
    iconLink.rel='icon';
    iconLink.type='image/x-icon';
    iconLink.href='/favicon.ico?v=kvl-gold-v1';
    document.head.appendChild(iconLink);
  }
  if(!document.querySelector('link[href*="pretendard-global.css"]')){const fontLink=document.createElement('link');fontLink.rel='stylesheet';fontLink.href='assets/css/pretendard-global.css?v=20260725-1';document.head.appendChild(fontLink)}
  if(!document.querySelector('link[href*="school-logo-runtime.css"]')){const logoStyle=document.createElement('link');logoStyle.rel='stylesheet';logoStyle.href='assets/css/school-logo-runtime.css?v=20261027-1';document.head.appendChild(logoStyle)}
  if(!document.querySelector('script[src*="school-logo-runtime.js"]')){const logoScript=document.createElement('script');logoScript.src='assets/js/school-logo-runtime.js?v=20261027-1';logoScript.defer=true;document.head.appendChild(logoScript)}
  if(!document.querySelector('script[src*="avc-continental-gender-runtime.js"]')){const genderScript=document.createElement('script');genderScript.src='assets/js/avc-continental-gender-runtime.js?v=20260903-2';genderScript.defer=true;document.head.appendChild(genderScript)}
  if(PRIVATE_REVIEW_MODE){
    const robotsContent='noindex,nofollow,noarchive,nosnippet,noimageindex';
    const ensureMeta=(name,content)=>{
      let meta=document.head.querySelector(`meta[name="${name}"]`);
      if(!meta){meta=document.createElement('meta');meta.name=name;document.head.appendChild(meta)}
      meta.content=content;
    };
    ensureMeta('robots',robotsContent);
    ensureMeta('googlebot',robotsContent);
    ensureMeta('bingbot',robotsContent);
    document.head.querySelectorAll('script[type="application/ld+json"]').forEach(script=>script.remove());
    document.documentElement.dataset.siteMode='private-review';
    addEventListener('DOMContentLoaded',()=>{
      if(!document.querySelector('.kvl-review-mode-badge')){
        document.body.insertAdjacentHTML('beforeend','<div class="kvl-review-mode-badge" role="status" style="position:fixed;right:14px;bottom:14px;z-index:1900;padding:7px 10px;border:1px solid #e4c76d;border-radius:999px;background:#fff8df;color:#72520a;font:800 11px Pretendard,Arial,sans-serif;box-shadow:0 5px 16px rgba(15,35,63,.12)">비공개 · 데이터 검수 중</div>');
      }
    },{once:true});
  }

  const MATCH_PREFIX='KVL-M-2026-VNL-';
  const toCanonical=id=>{const v=String(id||'');const m=v.match(/^KVL-M-(\d{6})$/);return m?`${MATCH_PREFIX}${m[1]}`:v};
  const toLegacy=id=>{const v=String(id||'');const m=v.match(/^KVL-M-2026-VNL-(\d{6})$/);return m?`KVL-M-${m[1]}`:v};
  window.KVLMatchIds={toCanonical,toLegacy};

  const favoritesKey='kvl.favoriteMatches.v1';
  try{const saved=JSON.parse(localStorage.getItem(favoritesKey)||'[]');const migrated=[...new Set(saved.map(toCanonical))];if(JSON.stringify(saved)!==JSON.stringify(migrated))localStorage.setItem(favoritesKey,JSON.stringify(migrated))}catch{}

  document.documentElement.classList.add('kvl-sidebar-shell-ready');
  try{document.documentElement.classList.toggle('kvl-sidebar-pref-collapsed',localStorage.getItem('kvl.sidebarCollapsed.v1')==='1')}catch{}

  const path=(location.pathname.split('/').pop()||'index.html').toLowerCase();
  const params=new URLSearchParams(location.search);

  if(path==='international-competition-avc-women-continental-2026.html'){
    const ensureAvcWomenVenueKpi=()=>{
      const kpis=document.querySelector('#overview .avc-kpis');
      if(!kpis)return;
      if(!document.getElementById('kvlAvcWomenVenueKpi')){
        const card=document.createElement('div');
        card.id='kvlAvcWomenVenueKpi';
        card.className='kvl-avc-venue-kpi';
        card.setAttribute('aria-label','대회 장소: 중국 톈진 올림픽 센터 체육관');
        card.innerHTML='<span>장소</span><strong>중국 톈진</strong><small>올림픽 센터 체육관</small>';
        kpis.appendChild(card);
      }
      if(!document.getElementById('kvlAvcWomenVenueKpiStyle')){
        const style=document.createElement('style');
        style.id='kvlAvcWomenVenueKpiStyle';
        style.textContent=`
          body[data-avc-gender="women"] #overview .avc-kpis .kvl-avc-venue-kpi{box-sizing:border-box;padding:22px;border:1px solid var(--kvl-women-line,#EDBED0);border-radius:18px;background:var(--kvl-women-soft-2,#FFF8FB)}
          body[data-avc-gender="women"] #overview .avc-kpis .kvl-avc-venue-kpi span,body[data-avc-gender="women"] #overview .avc-kpis .kvl-avc-venue-kpi small{display:block;color:#748397;font-size:inherit;font-weight:400;line-height:1.35}
          body[data-avc-gender="women"] #overview .avc-kpis .kvl-avc-venue-kpi strong{display:block;margin-top:10px;color:var(--kvl-women-dark,#A43F68);font-size:20px;line-height:1.35;word-break:keep-all}
          body[data-avc-gender="women"] #overview .avc-kpis .kvl-avc-venue-kpi small{margin-top:3px;white-space:nowrap}
          @media (min-width:901px){body[data-avc-gender="women"] #overview .avc-kpis{grid-template-columns:repeat(5,minmax(0,1fr))!important}}
          @media (min-width:681px) and (max-width:900px){body[data-avc-gender="women"] #overview .avc-kpis{grid-template-columns:repeat(3,minmax(0,1fr))!important}body[data-avc-gender="women"] #overview .avc-kpis .kvl-avc-venue-kpi{grid-column:span 2}}
          @media (max-width:680px){body[data-avc-gender="women"] #overview .avc-kpis .kvl-avc-venue-kpi{grid-column:1/-1;min-height:92px;padding:13px 12px;border-radius:14px}body[data-avc-gender="women"] #overview .avc-kpis .kvl-avc-venue-kpi strong{font-size:20px;line-height:1.2;letter-spacing:-.035em;white-space:nowrap}}
        `;
        document.head.appendChild(style);
      }
    };
    const watchAvcWomenVenueKpi=()=>{
      const kpis=document.querySelector('#overview .avc-kpis');
      if(!kpis)return;
      ensureAvcWomenVenueKpi();
      new MutationObserver(()=>ensureAvcWomenVenueKpi()).observe(kpis,{childList:true});
    };
    if(document.readyState==='loading')addEventListener('DOMContentLoaded',watchAvcWomenVenueKpi,{once:true});
    else watchAvcWomenVenueKpi();
  }

  const UNIVERSITY_COMPETITION_PATHS=new Set(['university-competition.html','university-competition-danyang.html']);
  if(UNIVERSITY_COMPETITION_PATHS.has(path)){
    const kuvlLogoPath='assets/images/universities/kuvf-logo.png';
    const applyKuvfLogo=()=>{
      const el=document.getElementById('cdCompetitionLogo');
      if(!el)return;
      const current=el.querySelector('img');
      if(current&&current.getAttribute('src')===kuvlLogoPath)return;
      el.innerHTML=`<img src="${kuvlLogoPath}" alt="한국대학배구연맹 로고" loading="eager">`;
    };
    const watchKuvfLogo=()=>{
      const el=document.getElementById('cdCompetitionLogo');
      if(!el)return;
      applyKuvfLogo();
      new MutationObserver(applyKuvfLogo).observe(el,{childList:true,subtree:true});
    };
    if(document.readyState==='loading')addEventListener('DOMContentLoaded',watchKuvfLogo,{once:true});
    else watchKuvfLogo();
  }

  const matchId=params.get('id');
  if(path==='match.html'&&matchId){
    const canonical=toCanonical(matchId);
    const legacy=toLegacy(canonical);
    window.KVL_CANONICAL_MATCH_ID=canonical;
    if(legacy!==matchId){
      const temporary=new URL(location.href);temporary.searchParams.set('id',legacy);history.replaceState(history.state,'',temporary);
      setTimeout(()=>{const restored=new URL(location.href);restored.searchParams.set('id',canonical);history.replaceState(history.state,'',restored)},0);
    }
  }

  const rewriteMatchLinks=root=>(root||document).querySelectorAll?.('a[href*="match.html?id="]').forEach(anchor=>{
    try{const url=new URL(anchor.getAttribute('href'),location.href);const id=url.searchParams.get('id');if(!id)return;url.searchParams.set('id',toCanonical(id));anchor.setAttribute('href',`${url.pathname.split('/').pop()}${url.search}${url.hash}`)}catch{}
  });
  rewriteMatchLinks(document);
  new MutationObserver(records=>records.forEach(record=>record.addedNodes.forEach(node=>{if(node.nodeType===1)rewriteMatchLinks(node)}))).observe(document.documentElement,{childList:true,subtree:true});

  document.querySelectorAll('body>.site-header,body>.kvl-unified-header').forEach(header=>header.style.display='none');
  if(!document.querySelector('link[href*="kvl-global-sidebar-v1.css"]')){const link=document.createElement('link');link.rel='stylesheet';link.href='assets/css/kvl-global-sidebar-v1.css?v=20261116-auth-1';document.head.appendChild(link)}
  if(!document.querySelector('link[href*="kvl-global-sidebar-submenus.css"]')){const link=document.createElement('link');link.rel='stylesheet';link.href='assets/css/kvl-global-sidebar-submenus.css?v=20260725-1';document.head.appendChild(link)}
  if(!document.querySelector('script[src*="kvl-global-sidebar-v1.js"]')){const script=document.createElement('script');script.src='assets/js/kvl-global-sidebar-v1.js?v=20261127-national-age-v1&menu=20261229';script.defer=true;document.head.appendChild(script)}

  if(path==='vnl.html'){
    if(!document.querySelector('link[href*="competition-hub.css"]')){const link=document.createElement('link');link.rel='stylesheet';link.href='assets/css/competition-hub.css?v=20260728-2';document.head.appendChild(link)}
    if(!document.querySelector('link[href*="vnl-schedule-stage.css"]')){const link=document.createElement('link');link.rel='stylesheet';link.href='assets/css/vnl-schedule-stage.css?v=20260728-1';document.head.appendChild(link)}

    const applyVnlCompetitionDesign=()=>{
      const main=document.querySelector('main');
      if(!main||main.dataset.competitionDesign==='1')return;
      main.dataset.competitionDesign='1';
      main.classList.add('competition-hub');

      const hero=document.querySelector('.vnl-hero');
      if(hero){
        hero.classList.add('competition-hero');
        if(!hero.querySelector(':scope > .competition-hero-content')){
          const content=document.createElement('div');
          content.className='competition-hero-content';
          [...hero.children].forEach(child=>content.appendChild(child));
          hero.appendChild(content);
        }
        hero.querySelector('.vnl-meta')?.classList.add('competition-meta');
      }

      const tabsWrap=document.querySelector('.vnl-tabs-wrap');
      const tabs=document.querySelector('.vnl-tabs');
      tabsWrap?.classList.add('competition-tabs-wrap');
      tabs?.classList.add('competition-tabs');
      if(tabs){
        const order=['overview','schedule','standings','teams','entries','players','resources'];
        const labels={overview:'개요',schedule:'일정·결과',standings:'순위',teams:'참가팀',entries:'엔트리',players:'선수',resources:'자료'};
        const links=new Map([...tabs.querySelectorAll('a[href^="#"]')].map(a=>[a.getAttribute('href').slice(1),a]));
        order.forEach(id=>{const link=links.get(id);if(link){link.textContent=labels[id];tabs.appendChild(link)}});
      }

      const schedule=document.querySelector('#schedule');
      if(schedule&&!schedule.dataset.scheduleRefined){
        schedule.dataset.scheduleRefined='1';
        schedule.classList.add('vnl-schedule-stage');
        const links=schedule.querySelector('.schedule-links');
        const calendarLink=links?.querySelector('a');
        const head=schedule.querySelector('.vnl-section-head');
        if(calendarLink&&head){
          const entry=document.createElement('div');
          entry.className='vnl-calendar-entry';
          entry.innerHTML='<div><strong>2026 VNL 남자부 월별 달력</strong><p>전체 경기 일정을 한국시간 기준 달력에서 확인하고, 경기 결과가 등록되면 같은 화면에서 확인합니다.</p></div>';
          const button=calendarLink.cloneNode(true);
          button.textContent='월별 달력 열기';
          entry.appendChild(button);
          head.insertAdjacentElement('afterend',entry);
        }
        if(links&&!schedule.querySelector('.vnl-team-filter-label')){
          const label=document.createElement('p');
          label.className='vnl-team-filter-label';
          label.textContent='국가별 일정 바로가기';
          links.insertAdjacentElement('beforebegin',label);
        }
      }
    };

    if(document.readyState==='loading')addEventListener('DOMContentLoaded',applyVnlCompetitionDesign,{once:true});
    else applyVnlCompetitionDesign();

    if(!document.querySelector('.kvl-season-context')){
      const season=params.get('season')||'2026';
      if(!params.get('season')){const normalized=new URL(location.href);normalized.searchParams.set('season',season);history.replaceState(history.state,'',normalized)}
      const context=document.createElement('div');
      context.className='kvl-season-context';
      context.innerHTML=`<div class="kvl-season-breadcrumb"><a href="competition.html">Competition</a><span>›</span><span>VNL Men</span><span>›</span><strong>${season}</strong></div><div class="kvl-season-switcher"><span>SEASON</span><a class="active" href="vnl.html?season=2026">2026</a></div>`;
      const main=document.querySelector('main');if(main)main.insertAdjacentElement('beforebegin',context);
      document.querySelectorAll('a[href="schedules.html?tournament=vnl"]').forEach(a=>a.href=`schedules.html?competition=vnl&season=${season}`);
      document.querySelectorAll('a[href*="schedules.html?tournament=vnl&team="]').forEach(a=>{const url=new URL(a.getAttribute('href'),location.href);a.href=`schedules.html?competition=vnl&season=${season}&team=${encodeURIComponent(url.searchParams.get('team')||'')}`});
    }
  }
})();
