(()=>{
  const path=(location.pathname.split('/').pop()||'index.html').toLowerCase();
  const params=new URLSearchParams(location.search);
  if(document.querySelector('.kvl-global-sidebar'))return;

  const now=new Date();
  const calendarYear=now.getFullYear();
  const calendarMonth=now.getMonth()+1;
  const scheduleHref=matchMedia('(max-width:767px)').matches
    ?`competition-calendar.html?view=month&year=${calendarYear}&month=${calendarMonth}`
    :`competition-calendar.html?view=year&year=${calendarYear}`;

  const competitionPages=new Set(['competition.html','competition-engine.html','vnl.html','match.html','japan.html','brazil.html','poland.html','iran.html','usa.html','france.html','argentina.html','italy.html','canada.html','belgium.html','cuba.html','slovenia.html','bulgaria.html','germany.html','serbia.html','turkiye.html','china.html','ukraine.html','avc-men-cup.html']);
  const nationalPages=new Set(['national-team.html','national-team-history.html','olympic-roadmap.html','national-team-history-verification.html','la28-volleyball-qualification.html','fivb-world-ranking-events.html','fivb-world-ranking-la28-2028.html']);
  const analysisPages=new Set(['player-compare.html','player-cohort.html']);
  const domesticPages=new Set(['domestic-competitions.html','danyang-university-2026.html','ibk-middle-high-2026.html','school-competition-results-2026.html','university-competitions.html','university-competition.html','university-competition-danyang.html','university-team.html','national-sports-festival-2026.html','national-youth-sports-festival-2026.html','comprehensive-competitions.html','national-sports-festival-volleyball-2026-unified-ui-prototype.html']);
  const vleaguePages=new Set(['v-league.html','kovo-cup.html','v-league-draft.html']);
  const isProCompetitionPrototype=path==='competition-engine-prototype.html'&&/^(?:v-league|kovo-cup)-(?:men|women)-/.test(params.get('competition')||'');
  const isProCompetitionProduction=path==='competition-engine.html'&&/^(?:v-league|kovo-cup)-(?:men|women)-/.test(params.get('competition')||'');
  const universityLeaguePages=new Set(['university-league.html']);
  const isSchoolCompetition=path==='competition-engine.html'&&/^(?:school-(?:spring|samcheok|iksan|presidents|ibk)-2026|cbs-2026)-(?:high|middle)-(?:men|women)$/.test(params.get('competition')||'');
  const isUniversityLeagueCompetition=path==='competition-engine.html'&&/^university-league-(?:men|women)-2026$/.test(params.get('competition')||'');
  const playerPages=new Set(['players.html','player.html','player-search.html','player-profile.html','growth-timeline.html']);
  const schedulePages=new Set(['schedules.html','competition-calendar.html']);
  const teamPages=new Set(['university-teams.html','teams.html']);
  const simulatorPages=new Set(['simulator.html','danyang-qualification-calculator.html']);
  const isInternationalPage=competitionPages.has(path)||path.startsWith('international-')||path.startsWith('avc-');
  let active='';
  if(path==='index.html'||path==='')active='home';
  else if(schedulePages.has(path))active='schedules';
  else if(vleaguePages.has(path)||isProCompetitionPrototype||isProCompetitionProduction)active='vleague';
  else if(nationalPages.has(path))active='national';
  else if(domesticPages.has(path)||universityLeaguePages.has(path)||isUniversityLeagueCompetition||isSchoolCompetition)active='domestic';
  else if(isInternationalPage)active='competition';
  else if(teamPages.has(path)||playerPages.has(path)||path==='draft-hub.html')active='players';
  else if(analysisPages.has(path)||path==='records.html')active='analysis';
  else if(simulatorPages.has(path)||path==='pamphlet-archive.html')active='tools';

  const icon={
    home:'<svg viewBox="0 0 24 24"><path d="M3 11.5 12 4l9 7.5"></path><path d="M5.5 10.5V20h13v-9.5"></path><path d="M9.5 20v-6h5v6"></path></svg>',
    calendar:'<svg viewBox="0 0 24 24"><rect x="3" y="5" width="18" height="16" rx="2"></rect><path d="M7 3v4M17 3v4M3 10h18"></path><path d="M8 14h.01M12 14h.01M16 14h.01M8 17h.01M12 17h.01"></path></svg>',
    globe:'<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"></circle><path d="M3.5 9h17M3.5 15h17M12 3c2.2 2.4 3.3 5.4 3.3 9S14.2 18.6 12 21c-2.2-2.4-3.3-5.4-3.3-9S9.8 5.4 12 3Z"></path></svg>',
    flag:'<svg viewBox="0 0 24 24"><path d="M5 21V4"></path><path d="M5 5h11l-2 4 2 4H5"></path></svg>',
    domestic:'<svg viewBox="0 0 24 24"><path d="M4 20h16M6 20V9h12v11M9 20v-5h6v5M5 9l7-5 7 5"></path></svg>',
    league:'<svg viewBox="0 0 24 24"><path d="M5 4h14v5c0 4-3 7-7 7s-7-3-7-7V4Z"></path><path d="M8 20h8M12 16v4M5 7H2c0 4 2 6 5 6M19 7h3c0 4-2 6-5 6"></path></svg>',
    calculator:'<svg viewBox="0 0 24 24"><rect x="4" y="3" width="16" height="18" rx="2"></rect><path d="M8 7h8M8 12h.01M12 12h.01M16 12h.01M8 16h.01M12 16h.01M16 16h.01"></path></svg>',
    teams:'<svg viewBox="0 0 24 24"><path d="M8 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6ZM16 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z"></path><path d="M2.5 20c.4-4 2.3-6 5.5-6s5.1 2 5.5 6M10.5 20c.4-4 2.3-6 5.5-6s5.1 2 5.5 6"></path></svg>',
    analysis:'<svg viewBox="0 0 24 24"><path d="M4 20V10M10 20V4M16 20v-7M22 20H2"></path><path d="m4 7 6-4 6 7 5-5"></path></svg>',
    file:'<svg viewBox="0 0 24 24"><path d="M5 3h11l3 3v15H5z"></path><path d="M16 3v4h4M8 11h8M8 15h8M8 19h5"></path></svg>',
    request:'<svg viewBox="0 0 24 24"><path d="M4 5h16v14H4z"></path><path d="m8 10 4 3 4-3"></path></svg>',
    chevron:'<svg viewBox="0 0 24 24"><path d="m9 6 6 6-6 6"></path></svg>',
    collapse:'<svg viewBox="0 0 24 24"><path d="m15 6-6 6 6 6"></path><path d="M20 4v16"></path></svg>',
    user:'<svg viewBox="0 0 24 24"><circle cx="12" cy="8" r="4"></circle><path d="M4.5 21c.7-5 3.2-7.5 7.5-7.5s6.8 2.5 7.5 7.5"></path></svg>'
  };

  const link=(key,href,svg,label,extra='')=>({type:'link',key,href,svg,label,extra});
  const group=(key,svg,label,children)=>({type:'group',key,svg,label,children});
  const items=[
    link('home','index.html',icon.home,'홈'),
    link('schedules',scheduleHref,icon.calendar,'경기일정'),

    {type:'divider'},
    group('vleague',icon.league,'프로 V-리그',[
      link('vleague-home','v-league.html',null,'V-리그 홈'),
      link('vleague-cup','competition-engine.html?competition=kovo-cup-men-2026',null,'KOVO컵'),
      link('vleague-draft','v-league-draft.html',null,'신인 드래프트')
    ]),
    group('national',icon.flag,'국가대표팀',[
      link('national-home','national-team.html',null,'대표팀 홈'),
      link('national-roadmap','olympic-roadmap.html',null,'올림픽·대표팀 로드맵'),
      link('national-age','national-team-history.html?scope=age',null,'연령별 대표팀')
    ]),
    group('domestic',icon.domestic,'국내대회',[
      link('domestic-university','university-competitions.html',null,'대학대회'),
      link('domestic-uleague','competition-engine.html?competition=university-league-men-2026',null,'대학 U-리그'),
      link('domestic-school','domestic-competitions.html?division=school',null,'중·고'),
      link('domestic-pro','domestic-competitions.html?division=pro',null,'프로·실업'),
      link('domestic-comprehensive','comprehensive-competitions.html',null,'종합대회')
    ]),
    group('competition',icon.globe,'국제대회',[
      link('competition-senior','international-competition-senior-national-team.html',null,'시니어 국가대표'),
      link('competition-university','competition.html?division=university',null,'국제 대학대회'),
      link('competition-club','competition.html?division=club',null,'국제 클럽대회')
    ]),

    {type:'divider'},
    group('players',icon.teams,'선수·팀',[
      link('players-list','players.html',null,'선수'),
      link('players-teams','teams.html',null,'팀'),
      link('players-draft','draft-hub.html',null,'Draft Hub'),
      link('analysis-compare','player-compare.html',null,'선수 비교'),
      link('analysis-cohort','player-cohort.html',null,'대표팀 세대추적'),
      link('analysis-records','records.html',null,'기록')
    ]),

    {type:'divider'},
    group('tools',icon.calculator,'TOOLS',[
      link('tools-simulator','simulator.html',null,'진출 계산기'),
      link('tools-pamphlet','pamphlet-archive.html',null,'팜플렛')
    ]),

    {type:'divider'},
    link('request','https://forms.gle/MFNYhJX6Bq5zeNmp8',icon.request,'요청하기','external')
  ];

  const isChildActive=(item)=>{
    if(item.key==='vleague-draft')return active==='vleague'&&path==='v-league-draft.html';
    if(item.key==='vleague-home')return active==='vleague'&&(path==='v-league.html'||((isProCompetitionPrototype||isProCompetitionProduction)&&/^v-league-/.test(params.get('competition')||'')));
    if(item.key==='vleague-cup')return active==='vleague'&&(path==='kovo-cup.html'||((isProCompetitionPrototype||isProCompetitionProduction)&&/^kovo-cup-/.test(params.get('competition')||'')));

    if(item.key==='national-home')return active==='national'&&path==='national-team.html';
    if(item.key==='national-roadmap')return active==='national'&&['olympic-roadmap.html','national-team-history-verification.html'].includes(path);
    if(item.key==='national-senior')return active==='national'&&path==='national-team-history.html'&&params.get('scope')==='senior';
    if(item.key==='national-age')return active==='national'&&path==='national-team-history.html'&&params.get('scope')==='age';

    if(item.key==='domestic-university')return active==='domestic'&&(path==='university-competitions.html'||path==='university-competition.html'||path==='university-competition-danyang.html'||path==='university-team.html'||params.get('division')==='university');
    if(item.key==='domestic-uleague')return active==='domestic'&&(universityLeaguePages.has(path)||isUniversityLeagueCompetition);
    if(item.key==='domestic-school')return active==='domestic'&&(params.get('division')==='school'||isSchoolCompetition);
    if(item.key==='domestic-pro')return active==='domestic'&&params.get('division')==='pro';
    if(item.key==='domestic-comprehensive')return active==='domestic'&&['comprehensive-competitions.html','national-sports-festival-2026.html','national-youth-sports-festival-2026.html','national-sports-festival-volleyball-2026-unified-ui-prototype.html'].includes(path);

    if(item.key==='competition-senior')return active==='competition'&&!((path==='competition.html'&&['university','club'].includes(params.get('division')))||path.startsWith('international-university-'));
    if(item.key==='competition-university')return active==='competition'&&((path==='competition.html'&&params.get('division')==='university')||path.startsWith('international-university-'));
    if(item.key==='competition-club')return active==='competition'&&path==='competition.html'&&params.get('division')==='club';

    if(item.key==='players-list')return active==='players'&&playerPages.has(path);
    if(item.key==='players-teams')return active==='players'&&teamPages.has(path);
    if(item.key==='players-draft')return active==='players'&&path==='draft-hub.html';

    if(item.key==='analysis-compare')return active==='analysis'&&path==='player-compare.html';
    if(item.key==='analysis-cohort')return active==='analysis'&&path==='player-cohort.html';
    if(item.key==='analysis-records')return active==='analysis'&&path==='records.html';

    if(item.key==='tools-simulator')return active==='tools'&&simulatorPages.has(path);
    if(item.key==='tools-pamphlet')return active==='tools'&&path==='pamphlet-archive.html';
    return active===item.key;
  };

  const renderLink=(item,child=false)=>{
    const current=isChildActive(item)||(!child&&active===item.key);
    const external=item.extra==='external';
    const aria=external?`${item.label}, 새 창 열림`:item.label;
    return `<a class="${child?'kvl-global-sub-link ':''}${current?'active':''}" href="${item.href}" aria-label="${aria}" title="${item.label}"${current?' aria-current="page"':''}${external?' target="_blank" rel="noopener"':''}>${item.svg?`<span class="kvl-global-icon">${item.svg}</span>`:''}<span class="kvl-global-label">${item.label}</span>${external?'<span class="kvl-global-external" aria-hidden="true">↗</span>':''}</a>`;
  };

  // Keep menu definitions available for reopening, without mounting hidden links.
  const hiddenMenuKeys=new Set(['players','tools','request']);
  const visibleItems=items.filter(item=>!hiddenMenuKeys.has(item.key));
  const renderNav=source=>source.filter((item,i,list)=>item.type!=='divider'||
    (i>0 && list[i-1].type!=='divider' && list.slice(i+1).some(next=>next.type!=='divider'))).map(item=>{
    if(item.type==='divider')return '<div class="kvl-global-divider" aria-hidden="true"></div>';
    if(item.type==='link')return renderLink(item);
    const current=active===item.key||item.children.some(isChildActive);
    return `<div class="kvl-global-group ${current?'open':''}" data-group="${item.key}"><button class="kvl-global-group-toggle ${current?'active':''}" type="button" aria-expanded="${current}"><span class="kvl-global-icon">${item.svg}</span><span class="kvl-global-label">${item.label}</span><span class="kvl-global-chevron">${icon.chevron}</span></button><div class="kvl-global-submenu">${item.children.map(child=>renderLink(child,true)).join('')}</div></div>`;
  }).join('');

  document.body.classList.add('kvl-sidebar-enabled');
  document.body.insertAdjacentHTML('afterbegin',`<aside class="kvl-global-sidebar" aria-label="K-Volley Lab 메뉴"><div class="kvl-global-sidebar-head"><a class="kvl-global-brand" href="index.html" aria-label="K-Volley Lab 홈"><span class="kvl-global-mark">K</span><strong>K-VOLLEY LAB</strong></a><button class="kvl-global-close" type="button" aria-label="메뉴 닫기">×</button></div><nav class="kvl-global-nav">${renderNav(visibleItems)}</nav><div style="display:none!important" class="kvl-global-account" id="kvlGlobalAccount"><a class="kvl-global-account-link" data-kvl-auth-link href="member-login.html"><span class="kvl-global-icon">${icon.user}</span><span class="kvl-global-label" data-kvl-auth-label>로그인</span><span class="kvl-global-account-role" data-kvl-auth-role hidden></span></a><button class="kvl-global-account-logout" type="button" data-kvl-auth-logout hidden>로그아웃</button></div><button class="kvl-global-collapse" type="button" aria-expanded="true" title="사이드바 접기"><span class="kvl-global-icon">${icon.collapse}</span><span class="kvl-global-collapse-label">접기</span></button></aside><div class="kvl-global-backdrop"></div><button class="kvl-global-toggle" type="button" aria-expanded="false" aria-controls="kvlGlobalSidebar" aria-label="메뉴 열기">☰ <span>메뉴</span></button>`);
  // One home-style mobile header for every page using the shared navigation.
  // Keep the menu control separate so opening it never follows the home link.
  const mobileHeader=document.createElement('a');
  mobileHeader.className='kvl-global-mobile-header';
  mobileHeader.href='/index.html';
  mobileHeader.setAttribute('aria-label','K-Volley Lab 홈으로 이동');
  mobileHeader.innerHTML='<img src="/assets/images/brand/kvl-ball-domestic-navywhite.webp" alt="" width="30" height="30"><span>K-Volley Lab</span>';
  document.body.prepend(mobileHeader);
  document.body.classList.add('kvl-mobile-header-enabled');
  const sidebar=document.querySelector('.kvl-global-sidebar');
  sidebar.id='kvlGlobalSidebar';
  const toggle=document.querySelector('.kvl-global-toggle');
  const close=document.querySelector('.kvl-global-close');
  const collapse=document.querySelector('.kvl-global-collapse');
  const backdrop=document.querySelector('.kvl-global-backdrop');
  const collapseKey='kvl.sidebarCollapsed.v1';
  let preferredCollapsed=document.documentElement.classList.contains('kvl-sidebar-pref-collapsed');
  try{preferredCollapsed=localStorage.getItem(collapseKey)==='1'}catch{}
  const setCollapsed=(value,persist=true)=>{preferredCollapsed=Boolean(value);const collapsed=preferredCollapsed&&innerWidth>900;document.documentElement.classList.toggle('kvl-sidebar-pref-collapsed',preferredCollapsed);document.body.classList.toggle('kvl-sidebar-collapsed',collapsed);collapse.setAttribute('aria-expanded',String(!collapsed));collapse.setAttribute('title',collapsed?'사이드바 펼치기':'사이드바 접기');collapse.querySelector('.kvl-global-collapse-label').textContent=collapsed?'펼치기':'접기';if(persist){try{localStorage.setItem(collapseKey,preferredCollapsed?'1':'0')}catch{}}};
  setCollapsed(preferredCollapsed,false);
  const open=()=>{sidebar.classList.add('open');backdrop.classList.add('show');document.body.classList.add('kvl-sidebar-open');toggle.setAttribute('aria-expanded','true');close.focus()};
  const shut=()=>{sidebar.classList.remove('open');backdrop.classList.remove('show');document.body.classList.remove('kvl-sidebar-open');toggle.setAttribute('aria-expanded','false')};
  toggle.addEventListener('click',()=>sidebar.classList.contains('open')?shut():open());
  close.addEventListener('click',()=>{shut();toggle.focus()});
  collapse.addEventListener('click',()=>setCollapsed(!preferredCollapsed));
  backdrop.addEventListener('click',shut);
  let adminShown=false;
  function updateMenus(){
    const session=window.KVLMemberSession;
    const admin=Boolean(session?.authenticated && session.access===true && session.role==='admin');
    if(admin===adminShown)return;
    adminShown=admin;
    sidebar.querySelector('.kvl-global-nav').innerHTML=renderNav(admin?items:visibleItems);
    const account=sidebar.querySelector('.kvl-global-account');
    if(admin)account.style.removeProperty('display');
    else account.style.setProperty('display','none','important');
  }
  window.addEventListener('kvl:member-session',updateMenus);
  updateMenus();
  sidebar.addEventListener('click',event=>{
    if(event.target.closest('a') && matchMedia('(max-width:900px)').matches)shut();
    const button=event.target.closest('.kvl-global-group-toggle');
    if(!button)return;
    const next=button.closest('.kvl-global-group').classList.toggle('open');
    button.setAttribute('aria-expanded',String(next));
  });
  document.addEventListener('keydown',e=>{if(e.key==='Escape'&&sidebar.classList.contains('open')){shut();toggle.focus()}});
  addEventListener('resize',()=>{if(innerWidth>900)shut();setCollapsed(preferredCollapsed,false)});
})();