// One current-season projection for the browser and the Google Sheets export.
(function (root, factory) {
  if (typeof module === 'object' && module.exports)
    module.exports = factory(require('./player-id-collision-quarantine-v1.js'));
  else root.KVLProCurrentMasterV1 = factory(root.KVLPlayerIdCollisionV1);
})(typeof window === 'object' ? window : globalThis, function (guard) {
  'use strict';
  const clubs = {
    M: {KAL:'대한항공', HDC:'현대캐피탈', WRC:'우리카드', KBI:'KB손해보험', KEP:'한국전력', OKF:'OK저축은행', SFB:'삼성화재'},
    W: {GSC:'GS칼텍스', KEX:'한국도로공사', HHC:'현대건설', HPS:'흥국생명', IBK:'IBK기업은행', RSP:'정관장', SOO:'SOOP'}
  };
  const notice = url => /^https:\/\/kovo\.co\.kr\/news\/official-notices\/\d+$/.test(url) ? url : '';
  function index(rows, key) {
    const result = new Map();
    for (const row of rows) {
      const k = key(row);
      if (k) result.set(k, result.has(k) ? null : row);
    }
    return result;
  }
  // Reviewed cases are bound to the actual season row, never to a name alone.
  // Club evidence: profile-enrichment-2026-27-v1 (KEP/HPS). WRC and HDC
  // use the confirmed pamphlet dates. IBK keeps the KOVO notation as supplied.
  const reviewed = {
    'KVL-P-001646':['WRC',3,'박상우','S',155579,'2003-08-08'],
    'KVL-P-001671':['KEP',6,'하승우','S',155581,'1995-06-02'],
    'KVL-P-001758':['HPS',17,'정호영','MB',155573,'2001-08-23'],
    'KVL-P-001760':['HPS',19,'표승주','OH',155573,'1992-08-07'],
    'KVL-P-001775':['IBK',14,'김채원','L',155574,'1997-08-15'],
    'KVL-P-001635':['HDC',11,'최민호','MB',155578,'1988-04-19'],
    'KVL-P-001527':['OKF',4,'배하준','MB',158550,'2001-07-31']
  };
  function reviewedBirth(item,p,n) {
    const {id,q,code,position,registration,rookie} = item;
    if (!Object.hasOwn(reviewed,id) || !p) return '';
    const [club,no,name,pos,noticeId,date] = reviewed[id];
    if (code !== club || q.name !== name || q.number !== no || position !== pos ||
        registration !== 'https://kovo.co.kr/news/official-notices/'+noticeId ||
        p.source_ref?.registration_source !== registration ||
        (p.identity?.birth_date && p.identity.birth_date !== date) ||
        (q.dob && q.dob !== date)) return '';
    if (id === 'KVL-P-001527' && (rookie?.player_id !== id || rookie.birth_year !== 2001 ||
        n?.name_ko !== name || n.birth_date !== date)) return '';
    return date;
  }

  // The 2026-27 men's pick and trainee sheet already contain these IDs.
  // Require both the school record and the precise KOVO registration.
  function schoolRegistration(item,school,national,bridge) {
    const {code,q,registration,gender,position,source} = item;
    if (gender !== 'M' || q.playerId || position !== 'L' || q.recordStatus !== 'official-notice-current-unlinked' ||
        q.currentProjectionStatus !== 'registration' || registration !== source) return;
    const kep = code === 'KEP' && q.name === '여광우' && q.number === 55;
    const ok = code === 'OKF' && q.name === '백창진' && q.number === 21 && q.officialRegisteredName === '백창진 (수런선수)';
    if (!kep && !ok) return;
    const id = kep ? 'KVL-P-000009' : 'KVL-P-000033';
    const p = school.get(id), old = p?.current_roster, n = national.get(id);
    const date = kep ? '2006-03-11' : '2004-11-14';
    if (registration !== 'https://kovo.co.kr/news/official-notices/'+(kep?158324:158550) ||
        p?.system.competition_level !== 'university' || p.identity.gender !== 'M' ||
        p.identity.birth_date !== date || (q.dob && q.dob !== date) ||
        old?.school_name !== (kep?'인하대학교':'홍익대학교') || old.position !== 'L' ||
        old.jersey_number !== (kep?5:7) || old.season !== 2026 ||
        ![q.name,kep?'이관우':q.name].includes(p.identity.name_ko)) return;
    if (kep && (n?.name_ko !== q.name || n.birth_date !== date || old.previous_school !== '송산고' ||
        bridge?.registered?.filter(r => r.applicant_id === 'KVL-DA-2026-27-M-77b9ffc98dd9be' &&
          r.name === q.name && r.team_code === code && r.number === q.number && r.position === position &&
          r.registration_source_url === registration && r.birth_year === 2006 && !r.player_id).length !== 1)) return;
    return p;
  }
  // Permanent assignments, 2026-12-19. Never derive an ID from list order.
  // The last field identifies the draft application, not a player ID.
  const issued = [
    ['KVL-P-001817','WRC',13,'안드레스 비예나','OP',160339,'2026-11-27'],
    ['KVL-P-001818','KBI',6,'미힐 아이테비 아히','OP',160546,'2026-11-30'],
    ['KVL-P-001819','KBI',13,'보이 아라네즈 아라비','OH',160524,'2026-11-30'],
    ['KVL-P-001820','KEP',15,'이율리','MB',159206,'2026-11-11','KVL-DA-2026-27-M-3e3f381a6c05cb'],
    ['KVL-P-001821','OKF',2,'곽명우','S',159134,'2026-11-10'],
    ['KVL-P-001822','GSC',16,'오해솔','OH',158701,'2026-11-05','KVL-DA-2026-27-W-6d00c71e57cbb6'],
    ['KVL-P-001823','HHC',23,'김윤우','S',158492,'2026-11-02'],
    ['KVL-P-001824','IBK',10,'오드리 박','S',158327,'2026-10-30'],
    ['KVL-P-001825','RSP',2,'김아중','L',158552,'2026-11-03','KVL-DA-2026-27-W-d14a553bfbd037'],
    ['KVL-P-001826','RSP',11,'김다솔','S',159854,'2026-11-20']
  ];
  function applyIssued(rows,players,school,national,bridge) {
    if (!Array.isArray(bridge?.registered)) return;
    for (const [id,club,no,name,pos,noticeId,date,app] of issued) {
      const gender = Object.hasOwn(clubs.M,club) ? 'M' : 'W';
      const matches = rows.filter(r => r.gender === gender && r.q.name === name);
      if (matches.length !== 1 || national.has(id) || rows.some(r => r.id === id)) continue;
      const item = matches[0], {q,code,registration,source,position} = item;
      const status = club === 'OKF' ? 'reinstatement' :
        ['KBI','WRC'].includes(club) ? 'foreign_or_asian_quota' : 'registration';
      if (item.id || code !== club || no !== q.number || pos !== position || q.dob ||
          q.registrationDate !== date || q.currentProjectionStatus !== status ||
          q.recordStatus !== 'official-notice-current-unlinked' || source !== registration ||
          registration !== 'https://kovo.co.kr/news/official-notices/'+noticeId) continue;
      const picks = bridge.registered.filter(r => r.player_id === id ||
        (r.gender === gender && r.name === name) || (app && r.applicant_id === app));
      if (app ? picks.length !== 1 || picks[0].applicant_id !== app || picks[0].player_id ||
          picks[0].gender !== gender || picks[0].name !== name || picks[0].number !== no ||
          picks[0].team_code !== club || picks[0].position !== pos ||
          picks[0].registration_source_url !== registration : picks.length) continue;
      const old = school.get(id);
      if (school.has(id) && (!old || old.source_ref?.issued_notice !== noticeId ||
          old.identity?.name_ko !== name || old.identity.gender !== gender)) continue;
      if (players.some(p => p !== old && p.identity?.name_ko === name && p.identity.gender === gender) ||
          [...national.values()].some(n => n?.name_ko === name)) continue;
      item.id = id;
      item.issued = old || {
        system:{player_id:id,competition_level:'professional',status:'active',data_scope:'domestic',
          id_status:'permanent',created_at:'2026-12-19',updated_at:'2026-12-19'},
        identity:{name_ko:name,gender,birth_date:''}, physical:{}, links:{}, roster_history:[],
        volleyball:{level:'professional',league:'V-League'},
        current_roster:{season:'2026-27',team_code:code,jersey_number:no,position},
        source_ref:{file:'data/competitions/v-league-'+(gender==='M'?'men':'women')+'-2026-27/rosters.json',
          registration_source:registration,last_change_source:source,issued_notice:noticeId,
          ...(app ? {applicant_id:app} : {})}
      };
    }
  }
  // 2026-12-19 approved professional identities. The old key remains national.
  // Target, pro name, birth, original national owner, club, original notice, prior national date.
  const split = {
    'KVL-P-001620':['KVL-P-001827', '김규민', '1990-12-28', '임시형', 'KAL', 155577],
    'KVL-P-001621':['KVL-P-001828', '한선수', '1985-12-16', '박성률', 'KAL', 155577],
    'KVL-P-001622':['KVL-P-001829', '류', '2000-09-23', '황동일', 'KAL', 157539],
    'KVL-P-001623':['KVL-P-001830', '케트진스키', '2000-01-27', '이종화', 'KAL', 157538],
    'KVL-P-001624':['KVL-P-001831', '조재영', '1991-08-21', '홍정표', 'KAL', 155577],
    'KVL-P-001625':['KVL-P-001832', '서현일', '2003-04-02', '김동근', 'KAL', 155577],
    'KVL-P-001626':['KVL-P-001833', '최준혁', '2004-03-25', '한기호', 'KAL', 155577],
    'KVL-P-001627':['KVL-P-001834', '정의영', '2007-07-05', '김요한', 'KAL', 155577],
    'KVL-P-001628':['KVL-P-001835', '김민재', '2003-04-04', '이영준', 'KAL', 155577],
    'KVL-P-001629':['KVL-P-001836', '김영태', '2002-06-04', '김태진', 'KAL', 155577],
    'KVL-P-001630':['KVL-P-001837', '이준호', '2007-05-22', '조용욱', 'KAL', 155577],
    'KVL-P-001631':['KVL-P-001838', '임재영', '1998-03-29', '강동진', 'KAL', 155577],
    'KVL-P-001632':['KVL-P-001839', '장추안', '1994-08-09', '송병일', 'HDC', 157527],
    'KVL-P-001633':['KVL-P-001840', '황승빈', '1992-08-26', '김학민', 'HDC', 155578],
    'KVL-P-001634':['KVL-P-001841', '김진영', '2002-08-21', '임동규', 'HDC', 155578],
    'KVL-P-001635':['KVL-P-001608', '최민호', '1988-04-19', '곽동혁', 'HDC', 155578, '1988-04-28'],
    'KVL-P-001636':['KVL-P-001842', '레오', '1990-03-23', '최성범', 'HDC', 157526],
    'KVL-P-001637':['KVL-P-001843', '이재현', '2002-10-21', '진현우', 'HDC', 155578],
    'KVL-P-001638':['KVL-P-001844', '이준협', '2001-04-27', '임도헌', 'HDC', 155578],
    'KVL-P-001639':['KVL-P-001845', '이승준', '2000-11-30', '이병용', 'HDC', 155578],
    'KVL-P-001640':['KVL-P-001513', '배준솔', '2006-04-24', '서남원', 'HDC', 155578, '2006-04-25'],
    'KVL-P-001641':['KVL-P-001846', '이시우', '1994-04-07', '강호인', 'HDC', 155578],
    'KVL-P-001642':['KVL-P-001847', '장아성', '2002-06-07', '어창선', 'HDC', 155578],
    'KVL-P-001643':['KVL-P-001848', '송원근', '1997-01-23', '이성희', 'HDC', 155578],
    'KVL-P-001644':['KVL-P-001849', '이시몬', '1992-11-09', '하종화', 'WRC', 155579],
    'KVL-P-001645':['KVL-P-001850', '한태준', '2004-04-05', '박삼룡', 'WRC', 155579],
  };
  function separate(item,p,n,school,national,ids,bridge) {
    const rule = split[item.id];
    if (!rule || !p || !n || item.gender !== 'M') return;
    const [target,name,birth,owner,club,noticeId,prior] = rule;
    if (n.name_ko !== owner || item.q.name !== name || item.birth !== birth ||
        item.code !== club || item.registration !== 'https://kovo.co.kr/news/official-notices/'+noticeId ||
        school.has(target) || ids.has(target) || guard.isConflict(target) ||
        bridge?.registered?.some(r => r.player_id === target)) return;
    const existing = national.get(target);
    if (prior ? existing?.name_ko !== name || ![prior,birth].includes(existing.birth_date)
              : national.has(target)) return;
    return target;
  }

  function build(players, men, women, links, rookies = [], bridge) {
    // Reprojecting a previous result must not allocate a second identity.
    players = players.map(p => {
      const old = p.system?.legacy_pro_id;
      if (!old || split[old]?.[0] !== p.system.player_id) return p;
      const {legacy_pro_id,...system} = p.system;
      return {...p,system:{...system,player_id:old}};
    });
    const profiles = index(players.filter(p => p.system?.competition_level === 'professional'), p => p.system.player_id);
    for (const p of players) {
      const id = p.system?.player_id, pro = profiles.get(id);
      if (pro && pro !== p && (!p.identity?.birth_date || p.identity.birth_date !== pro.identity.birth_date ||
        p.identity.gender !== pro.identity.gender || p.identity.name_ko !== pro.identity.name_ko)) profiles.set(id,null);
    }
    const national = index(links || [], p => p.player_id);
    const active = new Set(rookies.map(p => p.system.player_id));
    const draft = index((bridge?.registered || []).filter(r => active.has(r.player_id)),
      r => [r.gender,r.team_code,r.name,r.number,r.registration_source_url].join('|'));
    const rows = [];
    for (const [gender,data] of Object.entries({M:men,W:women})) {
      for (const [code,team] of Object.entries(clubs[gender])) {
        const list = data?.[code]?.players;
        if (!Array.isArray(list)) continue;
        for (const q of list) {
          const registration = notice(q.registrationSource);
          const source = notice(q.lastChangeSource);
          const rookie = draft.get([gender,code,q.name,q.number,registration].join('|'));
          const id = q.playerId || rookie?.player_id || '';
          const position = ({'아포짓(OP)':'OP','세터(S)':'S','미들블로커(MB)':'MB','리베로(L)':'L','아웃사이드히터(OH)':'OH'})[q.position] || q.position;
          rows.push({gender,code,team,q,id,registration,source,position,rookie});
        }
      }
    }
    const school = index(players,p => p.system?.player_id);
    for (const item of rows) {
      if (item.id) continue;
      const student = schoolRegistration(item,school,national,bridge);
      if (!student) continue;
      item.student = student;
      item.id = student.system.player_id;
    }
    applyIssued(rows,players,school,national,bridge);
    const additions = [], aliases = new Map(), confirmed = new Map();
    const ids = index(rows, x => x.id);
    const slot = x => x.code + ':' + Number(x.q.number);
    const numbers = index(rows, slot);
    const updates = new Map();
    for (const item of rows) {
      const {q,id,gender,code,team,registration,source,position,rookie} = item;
      const n = national.get(id), student = item.student;
      const p = item.issued || student || profiles.get(id);
      const reviewedDate = reviewedBirth(item,p,n);
      const birth = reviewedDate || p?.identity?.birth_date;
      const scoped = guard?.isConflict(id);
      const personName = student ? q.name : p?.identity?.name_ko;
      const current = p?.current_roster, person = p?.identity;
      const status = q.currentProjectionStatus;
      if (q.recordStatus === 'review-hold' || !status) item.reason = '공시 검수';
      else if (!id) item.reason = 'ID 미연결';
      else if (!links?.length || !guard || !ids.get(id) || !p)
        item.reason = 'ID 충돌 또는 원장 누락';
      else if (scoped && (!n || !n.name_ko || n.name_ko === q.name ||
        p.source_ref?.registration_source !== registration ||
        p.source_ref?.last_change_source !== source ||
        p.current_roster?.team_code !== code || p.current_roster?.jersey_number !== q.number ||
        p.current_roster?.position !== position))
        item.reason = 'ID 충돌 검수';
      else if (!scoped &&
        (national.has(id) && (!n || n.name_ko !== q.name || !n.birth_date || n.birth_date !== birth)))
        item.reason = 'ID 충돌 또는 원장 누락';
      else if (!registration || !source || !numbers.get(slot(item)) ||
        !/^(?:[1-9]|[1-9]\d)$/.test(q.number) || !/^(OH|OP|MB|L|S)$/.test(position))
        item.reason = '공시 또는 등번호 확인';
      else if ((!student && (p.system.competition_level !== 'professional' || current?.season !== '2026-27')) ||
        person?.gender !== gender || personName !== q.name ||
        (q.dob ? q.dob !== birth : !rookie && !student && !item.issued && !reviewedDate) ||
        (rookie && rookie.player_id !== id) || (active.has(id) && !rookie))
        item.reason = '인적사항 확인';
      else if (!student && ((code !== current.team_code && status !== 'transfer') ||
        (Number(q.number) !== Number(current.jersey_number) && !['number_change','transfer'].includes(status)) ||
        (position !== current.position && status !== 'position_change')))
        item.reason = '변경 근거 확인';
      else {
        const fields = {team_code:code,team_name:team,position};
        const identity = {...person,name_ko:personName};
        if (reviewedDate) {
          identity.birth_date = reviewedDate;
          identity.birth_year = Number(reviewedDate.slice(0,4));
        }
        item.birth = birth;
        const target = scoped && separate(item,p,n,school,national,ids,bridge);
        if (scoped && !target) {
          // Never export an ambiguous global ID. Only allow the existing isolated view.
          item.reason = '프로 전용 · 통합 ID 보류';
          item.profilePath = guard.profileUrl(id,'pro');
          if (reviewedDate) updates.set(p,{...p,identity});
          continue;
        }
        const next = {...p,identity, volleyball:{...p.volleyball,...fields},
          current_roster:{...current,...fields,jersey_number:Number(q.number),last_change_source:source}};
        if (target) {
          next.system = {...p.system,player_id:target,legacy_pro_id:id};
          aliases.set(id,target);
          if (national.has(target)) confirmed.set(target,birth);
          item.id = target;
        }
        if (student) {
          next.system = {...p.system,competition_level:'professional'};
          next.volleyball = {...fields,level:'professional',league:'V-League'};
          next.current_roster = {...fields,season:'2026-27',jersey_number:q.number,
            university:current.school_name,high_school:current.previous_school,
            latest_competition_name:'2026-27 V-리그',last_change_source:source};
          next.roster_history = [...(p.roster_history||[]),{...current}];
          next.source_ref = {file:'data/competitions/v-league-men-2026-27/rosters.json',
            registration_source:registration,last_change_source:source};
        }
        if (item.issued && !school.has(id)) additions.push(next);
        else updates.set(p,next);
        item.playerId = item.id;
        item.profilePath = guard.profileUrl(item.id,'pro');
      }
    }
    const canonicalLinks = (links || []).map(n => confirmed.has(n.player_id)
      ? {...n,birth_date:confirmed.get(n.player_id)} : n);
    return {players:players.map(p => updates.get(p) || p).concat(additions), rows, aliases, canonicalLinks};
  }
  return {build,clubs};
});
