"""Offline comparison only. Keep the four private inputs outside the repository."""
from collections import Counter
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
import argparse
import json
import re
import sys
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from quality_audit.roster_source_v2 import RANGE, pro_sheet


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def read(path):
    return json.loads((ROOT / path).read_bytes())


def normalized(value):
    return re.sub('[^a-z0-9]', '', unicodedata.normalize('NFKD', value).lower())


def official(url):
    m = re.fullmatch(r'https://en\.volleyballworld\.com/volleyball/competitions/[\w/-]+/players/(\d+)/?', str(url))
    return m[1] if m else None


def international(workbook, bundle):
    import openpyxl
    check(sha256(workbook.read_bytes()).hexdigest() ==
          '3a3beb0dfd4332ab434c7304970ef87ff40d7d5bf0d823b62680a098767a1c73', 'V25 revision')
    book = openpyxl.load_workbook(workbook, read_only=True, data_only=True)
    try:
        # Do not retain salary or scouting notes.
        archive = [(official(r[14]), r[2], r[5], r[6], r[7], r[8], r[10], r[11])
                   for r in book['전체_엔트리'].iter_rows(min_row=2, max_col=15, values_only=True)
                   if official(r[14])]
    finally:
        book.close()
    with ZipFile(bundle) as z:
        raw = z.read('official-profile-facts.json')
    check(sha256(raw).hexdigest() ==
          '56f89c345f937e6baa46fce70510c939a152314cefd05db54f514a3a6cd6c9b9', 'Profile facts revision')
    facts = json.loads(raw)
    event = read('data/competitions/vnl-men-2026/data.json')['rosters']
    entries = [p for team in event.values() for p in team['players']]
    catalog = read('data/master/player_master_international_v1.json')
    result, seen = Counter(), set()
    for player in catalog:
        i, v = player['identity'], player['volleyball']
        code = official(player['links']['fivb_profile'])
        check(code and code not in seen, 'Missing or duplicate official ID')
        seen.add(code)
        rows = [r for r in archive if r[0] == code]
        public = [r for r in entries if official(r.get('vnlProfile')) == code]
        expected = (i['nationality'], normalized(i['name_en']), i['birth_date'], v['position'], player['physical']['height_cm'])
        if rows:
            check(len(rows) == len(public) == 1, 'Roster ambiguity')
            _, country, en, ko, pos, status, dob, height = rows[0]
            check((country, normalized(en), str(dob)[:10], pos, height) == expected, 'V25 identity mismatch')
            check(public[0]['dob'] == i['birth_date'] and public[0]['entryStatus'] == status, 'Event mismatch')
            result['archive'] += 1
            result['korean_variants'] += int(ko != i['name_ko'])
            result['status_differences'] += int(status != v['entry_status'])
            result[status] += 1
        else:
            profiles = [r for r in facts if official(r['url']) == code]
            check(not public and len(profiles) == 1 and profiles[0]['verified'] is True, 'Missing independent profile')
            f = profiles[0]
            country = {'JP': 'Japan', 'PL': 'Poland', 'BR': 'Brazil'}[f['nationality']]
            check((country, normalized(f['name']), datetime.strptime(f['dob'], '%d/%m/%Y').date().isoformat(),
                   f['position'], int(f['height'])) == expected, 'Profile mismatch')
            result['profile_only'] += 1
    check(len(seen) == 221 and result['profile_only'] == len(facts) == 43, 'Incomplete international comparison')
    return result


def review_missing_birth(player, row, profiles, roster, links, corrections):
    """Classify a display source without resolving dates or joining accounts."""
    ident, club = player['identity'], player['current_roster']
    pid, name = player['system']['player_id'], ident['name_ko']
    team, number = club['team_code'], club['jersey_number']
    check(row[5] == club['position'], 'Sheet position differs on missing birth')
    matches = [x for x in profiles if (x['gender'], x['team'], x['name'], x['number'], x['position']) ==
               (ident['gender'], team, name, number, club['position'])]
    check(len(matches) == 1 and matches[0].get('profileCode'), 'Missing or ambiguous KOVO profile')
    profile = matches[0]
    current = [x for x in roster[team]['players'] if x.get('playerId') == pid]
    check(len(current) == 1 and (current[0]['name'], current[0]['number'], current[0]['position']) ==
          (name, number, club['position']), 'Roster identity mismatch')
    entry = current[0]
    date = row[4].replace('.', '-')
    check(bool(date) and not entry.get('dob') and profile.get('dob'), 'Missing or resolved date evidence')
    if profile.get('calendarUnspecified'):
        check(entry.get('dobStatus') == 'calendar-unconfirmed' and entry['sourceDob'] == profile['dob'],
              'Calendar evidence changed')
        category = 'calendar_pending'
    else:
        check(entry.get('dobStatus') == 'source-conflict' and date == entry['comparisonDob']
              and entry['sourceDob'] != date and profile['dob'] in (date, entry['sourceDob']),
              'Date evidence changed')
        category = 'profile_matches_sheet' if date == profile['dob'] else 'profile_differs_sheet'
    if row[7] and row[7] != pid:
        legacy = [r for r in corrections if r['new_id'] == pid and r['name'] == name
                  and r['team'] == team and r['gender'] == ident['gender'] and r['number'] == number]
        check(len(legacy) == 1, 'Missing professional ID correction')
        old = legacy[0]['old_id']
        owners = [x for x in links if x['player_id'] == old]
        national = [x for x in links if x['player_id'] == row[7]]
        check(old != row[7] and len(owners) == 1 and owners[0]['name_ko'] != name
              and len(national) == 1 and national[0]['name_ko'] == name
              and national[0]['birth_date'] == date and not any(x['player_id'] == pid for x in links),
              'National and professional ID separation needs review')
    return category


def domestic(sheet, gender):
    values = json.loads(sheet.read_bytes())
    if isinstance(values, dict):
        values = values['values']
    source = pro_sheet(dict(range=RANGE, majorDimension='ROWS', values=values))
    reviewed = {r['id'] for r in source['rows'] if r['reviewed'] and r['dob']}
    rows = [r + [''] * (11 - len(r)) for r in values[1:] if any(r)]
    check(len(rows) == {'M': 127, 'W': 121}[gender] and
          all(r[0] == {'M': '남', 'W': '여'}[gender] for r in rows), 'Sheet scope')
    def fields(r):
        return (r[1], str(r[2]), r[3], r[4].replace('.', '-'), r[5])
    catalog = read('data/master/player_master_pro_vleague_2026_27_v1.json')
    profiles = read('data/team-rosters/v-league/kovo-profile-reviews-2026-27.json')['players']
    division = 'men' if gender == 'M' else 'women'
    roster = read(f'data/competitions/v-league-{division}-2026-27/rosters.json')
    links = read('data/national/player_id_links_v1.json')['links']
    corrections = read('config/quality-audit/player-corrections-v2.json')['id_corrections']
    result, used = Counter(), set()
    for p in catalog:
        i, c = p['identity'], p['current_roster']
        if i['gender'] != gender:
            continue
        pid = p['system']['player_id']
        target = (c['team_name'], str(c['jersey_number']), i['name_ko'], i['birth_date'], c['position'])
        candidates = [(j, r) for j, r in enumerate(rows) if fields(r)[:3] == target[:3]]
        if not candidates:
            result['no_team_number_name_match'] += 1
            continue
        check(len(candidates) == 1 and candidates[0][0] not in used, 'Ambiguous sheet key')
        j, row = candidates[0]
        used.add(j)
        if fields(row) != target:
            result['field_difference'] += 1
            if not i['birth_date']:
                result['blank_local_birth'] += 1
                result[review_missing_birth(p, row, profiles, roster, links, corrections)] += 1
            if row[7] and row[7] != pid:
                result['different_id_on_exception'] += 1
            continue
        check(bool(i['birth_date']), 'Empty dates cannot confirm identity')
        result['five_fields'] += 1
        if not row[7]:
            result['no_confirmed_id'] += 1
        elif row[7] != pid:
            result['conflicting_id'] += 1
        else:
            result['id_reviewed' if pid in reviewed else 'id_review_pending'] += 1
    result['sheet_only'] = len(rows) - len(used)
    check(len(used) + result['no_team_number_name_match'] == {'M': 131, 'W': 121}[gender], 'Catalog scope')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    for arg in ('workbook', 'bundle', 'men', 'women'):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    print(json.dumps({'international': international(args.workbook, args.bundle),
                      'men': domestic(args.men, 'M'), 'women': domestic(args.women, 'W')}, sort_keys=True))
