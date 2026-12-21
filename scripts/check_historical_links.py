"""Review the actual timeline and VNL calendar without generating or committing files."""
import argparse
from datetime import datetime
from html.parser import HTMLParser
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UNIVERSITY = 'data/master/player_master_229_v2.json'
INTERNATIONAL = 'data/master/player_master_international_v1.json'
TIMELINE = 'data/timeline/player_timeline_v1.json'
CALENDAR = 'data/matches/vnl-2026-calendar.json'


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def by_id(items, key):
    index = {key(i): i for i in items}
    require(len(index) == len(items) and all(index), 'DUPLICATE_OR_EMPTY_ID')
    return index


def generate_events(players, kind):
    """Rebuild the immutable 2026 snapshot in memory, keyed only by current IDs."""
    for player in players:
        system = player['system']
        pid = system['player_id']
        national = kind == 'national_team'
        if national:
            legacy = system['legacy_player_id']
            require(pid.startswith('KVL-I-') and legacy == pid.replace('KVL-I-', 'KVL-P-'), 'LEGACY_ID')
            facts = player['volleyball']
            organization = facts['national_team']
            require(facts['entry_status'] in ('Active', 'Reserve'), 'ENTRY_STATUS')
            note = '2026 VNL 대표팀 엔트리 기준 · ' + facts['entry_status']
        else:
            require(pid.startswith('KVL-P-'), 'DOMESTIC_ID')
            legacy = pid
            school = player['current_roster']['school_name']
            organization = '목포대학교' if school == '국립목포대학교' else school
            note = '2026 대학부 공개 명단 기준'
        # The historical event identifier is immutable. Never use it for a player lookup.
        yield pid, dict(event_id=legacy + '-TL-001', start_date='2026-01-01', end_date='',
                        year=2026, event_type=kind, organization=organization,
                        team=organization + ' 남자대표팀' if national else organization,
                        position=facts['position'] if national else '', status='current',
                        note=note, source_ids=player['source_ids'])


def timeline(domestic, overseas, history):
    ids = set()
    actual = by_id(history, lambda x: x['player_id'])
    for players, size, kind in [(domestic, 229, 'education_team'), (overseas, 221, 'national_team')]:
        require(len(players) == size, 'MASTER_COUNT')
        for player, (pid, expected) in zip(players, generate_events(players, kind), strict=True):
            require(pid not in ids and pid in actual, 'MASTER_ID_COVERAGE')
            ids.add(pid)
            events = actual[pid]['events']
            require(len(events) == 1, '2026_SNAPSHOT_COUNT')
            event = events[0]
            require(event['event_id'] == expected['event_id'] and event['event_type'] == kind
                    and event['year'] == 2026, 'EVENT_IDENTITY')
            require(event['source_ids'] and event['source_ids'] == player['source_ids'], 'SOURCE_LINK')
            if kind == 'education_team':
                school = player['current_roster']['school_name']
                # The source code, not a fuzzy name comparison, identifies the old Mokpo spelling.
                if school == '국립목포대학교' and event['organization'] == '목포대학교':
                    require(all('-UNIV-2026-MOKPO-' in s for s in event['source_ids']), 'SCHOOL_SOURCE')
                else:
                    require(event['organization'] == school, 'SCHOOL_LINK')
            else:
                require(event['organization'] == player['volleyball']['national_team']
                        and event['position'] == player['volleyball']['position'], 'NATIONAL_LINK')
            require(event == expected, 'EVENT_FIELDS')
    require(ids == set(actual), 'UNEXPECTED_HISTORY')
    return len(actual)


class Markup(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.links, self.scripts, self.ids = set(), set(), set()
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'a':
            self.links.add(attrs.get('href'))
        if tag == 'script' and 'src' in attrs:
            self.scripts.add(attrs['src'].split('?')[0])
        self.ids.add(attrs.get('id'))


def schedule(vnl, page, router, calendar, controls, data, fixtures):
    require('schedules.html?tournament=vnl' in Markup(vnl).links, 'HUB_LINK')
    hub = Markup(page)
    require({'calendarArea', 'scheduleSeasonSelector'} <= hub.ids and
            {'assets/js/schedules-router.js', 'assets/js/schedules-hub-controls.js'} <= hub.scripts,
            'SCHEDULE_SHELL')
    require('assets/js/schedules-v3.js' in router and CALENDAR in calendar and CALENDAR in controls
            and "get('team')" in calendar and "get('team')" in controls, 'CALENDAR_WIRING')
    rows = data['matches']
    require(data['competition'] == 'vnl' and data['season'] == 2026 and len(rows) == 116, 'CALENDAR_SCOPE')
    require(len(fixtures) == len(rows), 'FIXTURE_COUNT')
    seen = set()
    for number, (row, match) in enumerate(zip(rows, fixtures), 1):
        require(len(row) == 7, 'ROW_SHAPE')
        date, time, week, home, away, score, place = row
        stamp = datetime.strptime(date + ' ' + time, '%Y-%m-%d %H:%M')
        require(stamp.year == 2026 and week in (1, 2, 3, 4) and home and away and home != away
                and place, 'INVALID_MATCH')
        # The calendar creates its detail ID from the array position. Do not sort
        # semifinals by time or the two links will point to different games.
        require(match['id'] == f'KVL-M-{number:06d}' and (date, time, home, away) ==
                (match['date'], match['time'], match['home']['name'], match['away']['name']),
                'CALENDAR_LINK')
        sets = match['score']
        require(score and score == f"{sets['home']}-{sets['away']}", 'RESULT_LINK')
        key = (stamp, home, away)
        require(key not in seen, 'DUPLICATE_MATCH')
        seen.add(key)
    return len(seen)


def run(mode, root=ROOT):
    def text(path):
        return (root / path).read_text(encoding='utf-8')
    if mode == 'timeline':
        count = timeline(*(json.loads(text(p)) for p in (UNIVERSITY, INTERNATIONAL, TIMELINE)))
        print(f'Linked {count} events to the reviewed catalog. No changes written.')
    elif mode == 'schedule':
        count = schedule(*(text(p) for p in ('vnl.html', 'schedules.html',
            'assets/js/schedules-router.js', 'assets/js/schedules-v3.js',
            'assets/js/schedules-hub-controls.js')), json.loads(text(CALENDAR)),
            json.loads(text('data/competitions/vnl-men-2026/data.json'))['matches'])
        scores = json.loads(text('data/results/vnl-2026-men-set-scores.json'))['matches']
        detail = by_id(scores, lambda m: m['match_id'])
        require(len(detail) == count, 'DETAIL_COUNT')
        for match in json.loads(text('data/competitions/vnl-men-2026/data.json'))['matches']:
            row = detail.get(match['id'])
            require(row and match['score'] == dict(home=row['home_sets'], away=row['away_sets'],
                                                   sets=row['sets']), 'DETAIL_RESULT')
        compact = json.loads(text('data/results/vnl-2026-set-scores.json'))['results']
        require(len(compact) == 108, 'PRELIMINARY_COUNT')
        for n, row in enumerate(compact, 1):
            mid = f'KVL-M-{n:06d}'
            full = detail[mid]
            require(row == [mid, full['home_sets'], full['away_sets'],
                            [[s['home'], s['away']] for s in full['sets']]], 'PRELIMINARY_RESULT')
        for page, consumer in [('match.html', 'match-detail-data-v2'), ('vnl.html', 'vnl-competition-dashboard'),
                               ('vnl.html', 'vnl-competition-enhancements')]:
            html = text(page)
            provider = 'assets/js/vnl-2026-calendar-matches.js'
            script = f'assets/js/{consumer}.js'
            require({provider, script} <= Markup(html).scripts and html.index(provider) < html.index(script)
                    and 'KVLVnl2026Calendar.load()' in text(script), 'DETAIL_WIRING')
        print(f'Calendar navigation checked for {count} matches. No changes written.')
    else:
        raise ValueError('UNKNOWN_MODE')


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('mode', choices=('timeline', 'schedule'))
    run(cli.parse_args().mode)
