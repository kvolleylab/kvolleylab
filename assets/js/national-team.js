(async () => {
  'use strict';
  const root = document.querySelector('[data-national-team]');
  if (!root) return;
  const cfg = JSON.parse(root.dataset.nationalTeam);
  const source = cfg.dataSource || 'players.json';
  const archive = [
    'data/vnl/v25_argentina_belgium.json',
    'data/vnl/v25_usa_iran_slovenia_germany_serbia_turkiye.json'
  ].includes(source);
  const countries = new Set([cfg.name, cfg.countryKey, ...(cfg.countryKeys || [])].filter(Boolean));
  const el = id => document.getElementById(id);
  const nameKey = value => String(value || '').normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9]/g, '');
  const label = {active: 'Active', reserve: 'Reserve', unknown: '상태 미확인'};

  async function response(path) {
    const result = await fetch(path, {cache: 'no-store'});
    if (!result.ok) throw Error('roster unavailable');
    return result;
  }

  async function reviewedArchive() {
    const manifest = await (await response('scripts/quality_audit/public-review-manifest.json')).json();
    const proof = manifest.files?.[source];
    if (proof?.access_level !== 'PUBLIC' || proof.record_status !== 'VERIFIED' ||
        !proof.verified_at || !proof.source_ids?.length || !/^[a-f0-9]{64}$/.test(proof.sha256)) {
      throw Error('pending archive review');
    }
    const bytes = await (await response(source)).arrayBuffer();
    const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
    if (Array.from(hash, byte => byte.toString(16).padStart(2, '0')).join('') !== proof.sha256) {
      throw Error('archive changed');
    }
    const rows = JSON.parse(new TextDecoder().decode(bytes));
    if (!Array.isArray(rows)) throw Error('invalid archive');
    return rows.filter(player => countries.has(player.country));
  }

  async function legacyRoster() {
    const [sourceData, manifest] = await Promise.all([
      response(source).then(r => r.json()).catch(() => null),
      response('data/entries/vnl-2026-men-v25-status.json').then(r => r.json()).catch(() => null)
    ]);
    const rows = (Array.isArray(sourceData) ? sourceData : sourceData?.players || [])
      .filter(p => countries.has(p.country) || p.countryKo === cfg.nameKo);
    const team = [...countries].map(key => manifest?.teams?.[key]).find(Boolean);
    if (!team && !sourceData) throw Error('missing roster');
    if (!team) return rows;
    el('ntCoach').textContent = team.coach || cfg.coach || '확인 중';
    const byName = new Map(rows.map(p => [nameKey(p.name || p.fullName), p]));
    return ['active', 'reserve'].flatMap(status => (team[status] || []).map(name => {
      const hit = byName.get(nameKey(name));
      return {...hit, name: hit?.name || hit?.fullName || name, entryStatus: status};
    }));
  }

  function draw(id, players, status) {
    const table = el(id);
    table.replaceChildren();
    if (!players.length) {
      const cell = table.insertRow().insertCell();
      cell.colSpan = 8;
      cell.className = 'nt-empty';
      cell.textContent = label[status] + ' 선수 없음';
      return;
    }
    const sorted = [...players].sort((a, b) => (Number(a.number) || 999) - (Number(b.number) || 999) ||
      String(a.name || '').localeCompare(String(b.name || '')));
    for (const player of sorted) {
      const row = table.insertRow();
      if (archive) row.dataset.profileLink = 'withheld';
      row.insertCell().textContent = player.number ?? '';
      const cell = row.insertCell();
      const name = (archive ? player.name : player.name || player.fullName) || '';
      if (!archive && player.player_id && name) {
        const link = document.createElement('a');
        link.className = 'nt-player-link';
        link.href = 'player.html?id=' + encodeURIComponent(player.player_id);
        link.textContent = name;
        cell.append(link);
      } else {
        cell.textContent = name;
      }
      row.insertCell().textContent = (archive ? player.korean : player.nameKo || player.korean) || '';
      const pos = document.createElement('span');
      pos.className = 'nt-pos';
      pos.textContent = player.position || '';
      row.insertCell().append(pos);
      row.insertCell().textContent = player.height ? player.height + 'cm' : '';
      row.insertCell().textContent = player.dob || '';
      const badge = document.createElement('span');
      badge.className = 'nt-status ' + status;
      badge.textContent = label[status];
      row.insertCell().append(badge);
      const sourceCell = row.insertCell();
      const url = archive ? player.vnlProfile : player.officialSource || player.vnlProfile;
      if (url && /^https?:\/\//i.test(url)) {
        const link = document.createElement('a');
        link.className = 'nt-source';
        link.href = url;
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        link.textContent = 'Official';
        sourceCell.append(link);
      } else {
        sourceCell.textContent = '—';
      }
    }
  }

  const title = cfg.name + ' ' + (archive ? 'VNL 엔트리' : 'Active Entry');
  document.title = title + ' | K-Volley Lab';
  el('ntTitle').textContent = title;
  el('ntFlag').src = cfg.flag;
  el('ntFlag').alt = cfg.name + ' flag';
  el('ntLead').textContent = cfg.lead;
  el('ntCoach').textContent = cfg.coach || '확인 중';
  el('ntSchedule').href = 'schedules.html?tournament=vnl&team=' + encodeURIComponent(cfg.nameKo);
  try {
    const list = await (archive ? reviewedArchive() : legacyRoster());
    const groups = {active: [], reserve: [], unknown: []};
    for (const player of list) {
      const status = String((archive ? player.entryStatus : player.entryStatus || player.rosterStatus) || '').toLowerCase();
      groups[status === 'active' || status === 'reserve' ? status : 'unknown'].push(player);
    }
    if (groups.unknown.length) {
      const section = el('ntReserveSection').cloneNode(true);
      section.id = 'ntUnknownSection';
      section.querySelector('h2').textContent = label.unknown;
      section.querySelector('#ntReserveCount').id = 'ntUnknownCount';
      section.querySelector('#ntReserveBody').id = 'ntUnknownBody';
      el('ntReserveSection').after(section);
      draw('ntUnknownBody', groups.unknown, 'unknown');
      el('ntUnknownCount').textContent = groups.unknown.length + '명';
    }
    for (const key of ['Active', 'Reserve']) {
      const status = key.toLowerCase();
      draw('nt' + key + 'Body', groups[status], status);
      el('nt' + key).textContent = el('nt' + key + 'Count').textContent = groups[status].length + '명';
    }
    el('ntReserveSection').hidden = !groups.reserve.length;
    el('ntTotal').textContent = list.length + '명';
  } catch {
    const message = archive ? '명단 공개 검수 중' : '명단을 불러올 수 없습니다.';
    for (const id of ['ntActive', 'ntReserve', 'ntTotal']) el(id).textContent = '—';
    const cell = el('ntActiveBody').insertRow().insertCell();
    cell.colSpan = 8;
    cell.textContent = message;
    cell.className = 'nt-empty';
    el('ntReserveSection').hidden = true;
  }
})();
