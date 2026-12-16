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
  function build(players, men, women, links, rookies = [], bridge) {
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
    const ids = index(rows, x => x.id);
    const slot = x => x.code + ':' + Number(x.q.number);
    const numbers = index(rows, slot);
    const updates = new Map();
    for (const item of rows) {
      const {q,id,gender,code,team,registration,source,position,rookie} = item;
      const p = profiles.get(id), n = national.get(id);
      const current = p?.current_roster, person = p?.identity;
      const status = q.currentProjectionStatus;
      if (q.recordStatus === 'review-hold' || !status) item.reason = '공시 검수';
      else if (!id) item.reason = 'ID 미연결';
      else if (!links?.length || !guard || guard.isConflict(id) || !ids.get(id) || !p ||
        (national.has(id) && (!n || n.name_ko !== q.name || !n.birth_date || n.birth_date !== person?.birth_date)))
        item.reason = 'ID 충돌 또는 원장 누락';
      else if (!registration || !source || !numbers.get(slot(item)) ||
        !/^(?:[1-9]|[1-9]\d)$/.test(q.number) || !/^(OH|OP|MB|L|S)$/.test(position))
        item.reason = '공시 또는 등번호 확인';
      else if (p.system.competition_level !== 'professional' || current?.season !== '2026-27' ||
        person?.gender !== gender || person.name_ko !== q.name ||
        (q.dob ? q.dob !== person.birth_date : !rookie) ||
        (rookie && rookie.player_id !== id) || (active.has(id) && !rookie))
        item.reason = '인적사항 확인';
      else if ((code !== current.team_code && status !== 'transfer') ||
        (Number(q.number) !== Number(current.jersey_number) && !['number_change','transfer'].includes(status)) ||
        (position !== current.position && status !== 'position_change'))
        item.reason = '변경 근거 확인';
      else {
        const fields = {team_code:code,team_name:team,position};
        updates.set(p, {...p, volleyball:{...p.volleyball,...fields},
          current_roster:{...current,...fields,jersey_number:Number(q.number),last_change_source:source}});
        item.playerId = id;
        item.birth = person.birth_date;
      }
    }
    return {players:players.map(p => updates.get(p) || p), rows};
  }
  return {build,clubs};
});
