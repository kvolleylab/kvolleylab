"""Reconcile the December 15 notice snapshot. This module cannot approve an event."""
from hashlib import sha256
import json
from pathlib import Path

from kovo_club_view import digest, roster_digest
from kovo_notice_history_review import NOTICES, OUTPUT, PINS, SEASON, cases, need, one

PROFILES = 'data/team-rosters/v-league/kovo-profile-reviews-2026-27.json'
REPORT = 'docs/quality-audit/NOTICE_FOLLOWUP_20261215.md'
CANDIDATES = 'data/player-updates/official_candidates.json'
# A new roster, publication or notice index requires a fresh observation.
SNAPSHOT = {
    SEASON: '3febbc679778f2cbf433c809c3712b19ef01d5a42a95154c0496784493011e8e',
    OUTPUT: 'eda788a9a55fdfd5d714894e30070f8b19904c1380672bfca1d436b9942495c3',
    PROFILES: 'e62c002058963d41ae53e31c4785a749ecc9ea5a2368f2d600576da7b8da9041',
    NOTICES + 'index.json': 'eb86b0d2656170b8ce3f605d3b6e67453f1c245f08a31107383a4d78d5322f36',
    'config/quality-audit/player-corrections-v2.json': '7038cd97bc0739ff9b17e9289f059fc0d04bc0cd9c282ed60da2c6978940d1ec',
    REPORT: 'fe9814a37623a1e5dec15f5299ecd14fdd2fee160b40aebb8b5f0a76baf16f4f',
}
URL = 'https://kovo.co.kr/news/official-notices/'


def reconcile_players(names, season, view, profiles):
    need(view['season'] == profiles['season'] == '2026-27' and view['asOf'] == '2026-12-13'
         and profiles['asOf'] == '2026-12-10', 'revision')
    results = {}
    seen = set()
    for name, (code, status, number) in names.items():
        matches = [(club, p) for club, team in season.items() for p in team['players']
                   if ''.join(p['name'].split()) == name]
        if number in (158323, 158551):
            need(not matches, 'new_season_row')
            category = 'free_no_season_row'
        else:
            club, row = one(matches, 'season_row')
            need(code == club and row['playerId'] and row['playerId'] not in seen, 'season_identity')
            seen.add(row['playerId'])
            subset = view['teams'][code]
            need(roster_digest(season[code]['players'], subset['numbers']) == subset['rosterSha256']
                 and row['number'] not in subset['numbers'], 'club_subset')
            if status == 'FREE':
                release = one((n for n in profiles['freeAgencyNotices'] if n['noticeId'] == number), 'release')
                need(release['team'] == code and release['gender'] == 'M', 'release_team')
                person = one((p for p in release['players'] if p['name'] == name), 'release_player')
                need(row['lastChangeSource'] == URL + str(person['lastChangeNotice']), 'release_source')
                category = 'free_season_only'
            else:
                need(status == 'ARMY' and number == 160592, 'unknown_status')
                person = one((p for p in profiles['players'] if p.get('statusNotice') == number), 'military')
                need(person['team'] == code and person['gender'] == 'M' and person['name'] == name
                     and person['status'] == '군 복무 중'
                     and person['period'] == '2026.11.30 입대 · 2028.05.29 전역 예정', 'military_period')
                category = 'military_season_only'
            need(row['number'] == person['number'] and row['position'] == person['position']
                 and row['registrationSource'] == URL + str(person['registrationNotice']), 'registration')
        key = f'{number}-01'
        prior, count = results.get(key, (category, 0))
        need(category == prior, 'mixed_event')
        results[key] = (category, count + 1)
    need(set(results) == {f'{n}-01' for n in PINS}
         and all(results[f'{n}-01'][1] == pin[2] for n, pin in PINS.items()), 'coverage')
    return results


def snapshot(root, events):
    files = {}
    for relative, expected in SNAPSHOT.items():
        raw = (Path(root) / relative).read_bytes()
        need(sha256(raw).hexdigest() == expected, 'snapshot_changed')
        if relative != REPORT:
            files[relative] = json.loads(raw)
    candidates = json.loads((Path(root) / CANDIDATES).read_bytes())['candidates']
    reviewed = sorted((x for x in events if x['notice_id'] in PINS), key=lambda x: x['event_id'])
    urls = {URL + str(n) for n in PINS}
    evidence = sorted((x for x in candidates if x['source_url'] in urls), key=lambda x: x['source_url'])
    need(digest(reviewed) == '28cdec778b8d518f82beb92d6f1c243a73c47bde4cad428e318e3e4bf646d3be'
         and digest(evidence) == '990c2e26740e0829fa3b113f64448a36e62241a97abad7110e7ba8f99c3b37cc',
         'candidate_changed')
    names = cases(files[NOTICES + 'index.json']['notices'], events, candidates)
    return reconcile_players(names, files[SEASON], files[OUTPUT], files[PROFILES])
