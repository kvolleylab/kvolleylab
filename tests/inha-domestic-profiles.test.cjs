const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {JSDOM} = require(process.env.KVL_JSDOM_PATH || 'jsdom');
const read = file => fs.readFileSync(path.join(__dirname, '..', file), 'utf8');
const master = '/data/master/player_master_229_v2.json';
const roster = '/data/domestic/inha_roster_2026.json';
const players = JSON.parse(read('data/competitions/university-league-men-2026/rosters.json')).INHA.players;

async function open(page, mutate = () => {}) {
  const dom = new JSDOM(read('domestic/' + page.split('?')[0]), {
    url: 'https://kvl.test/domestic/' + page, runScripts: 'outside-only'
  });
  const {window} = dom;
  window.fetch = async url => {
    const file = new URL(url, window.location.href).pathname;
    assert.ok([master, roster].includes(file));
    const data = JSON.parse(read(file.slice(1)));
    if (file === master) mutate(data);
    return {ok: true, json: async () => data};
  };
  await window.eval(window.document.scripts[0].textContent);
  return window;
}

test('Inha search and linked profiles match all 16 U-League identities', async () => {
  const w = await open('search.html');
  try {
    const q = w.document.querySelector('#q');
    assert.equal(w.document.querySelectorAll('#list article').length, 16);
    for (const p of players) {
      q.value = p.name;
      q.dispatchEvent(new w.Event('input'));
      const links = w.document.querySelectorAll('#list a');
      assert.equal(links.length, 1);
      const href = links[0].getAttribute('href');
      assert.equal(href, 'profile.html?id=' + p.playerId);
      const detail = await open(href);
      try {
        assert.equal(detail.document.querySelector('#name').textContent, p.name);
        assert.ok(detail.document.querySelector('#identityTable').textContent.includes(p.dob));
      } finally { detail.close(); }
    }
  } finally { w.close(); }
});

test('same ID with a different school or season is not linked', async () => {
  for (const change of [{school_name: '다른 학교'}, {season: 2025}]) {
    const alter = list => Object.assign(list.find(p => p.system.player_id === 'KVL-P-000010').current_roster, change);
    const search = await open('search.html', alter);
    const detail = await open('profile.html?id=KVL-P-000010', alter);
    try {
      assert.equal(search.document.querySelectorAll('#list article').length, 15);
      assert.equal(detail.document.querySelector('#name').textContent, '선수 정보 오류');
    } finally { search.close(); detail.close(); }
  }
});
