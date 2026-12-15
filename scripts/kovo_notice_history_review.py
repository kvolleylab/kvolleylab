"""Read-only triage of five unresolved notices. Never grants a review or writes a ledger."""
import argparse
from datetime import datetime
import html
import re
from collections import defaultdict
import json
from pathlib import Path
import subprocess

from apply_player_corrections_v2 import verify_sources
from kovo_club_collect import MEN_CODES, normalize, providers
from kovo_official_notices import detail, korean_text, normalize_detail, request_json
from kovo_team_roster_publish import TEAM_CODE_BY_NAME
from kovo_club_view import OUTPUT

ROOT = Path(__file__).resolve().parents[1]
SEASON = 'data/competitions/v-league-men-2026-27/rosters.json'
NOTICES = 'data/kovo/official-notices/2026-27/'
# A change to the source body always requires fresh review. No name list is maintained here.
PINS = {
    158318: ('71868e064354c7e4e82057ac51a10006b026891152f7cc2f650b6c602a2ab2e0', 'FREE', 2),
    158323: ('2d5119a29e73251ae39477e523830e2f02d7812bf93cb6df2c8a0ae4028ae473', 'FREE', 2),
    158486: ('e3f2f2b063b98c20837566ccb8d79d6966403e864b45f3283df21271b2cd2fd7', 'FREE', 2),
    158551: ('7cdfe80a29d0e999e606599b499491701bee2aac5540376280dd3d40e95cab0a', 'FREE', 2),
    160592: ('26a8e2853a08f4d370a264e1c7fdd88be7512e5e4121c57d88d245767c074535', 'ARMY', 1),
}


class ReviewHold(ValueError):
    pass


def need(condition, reason):
    if not condition:
        raise ReviewHold(reason)


def one(items, reason):
    items = list(items)
    need(len(items) == 1, reason)
    return items[0]


def read(path):
    return json.loads((ROOT / path).read_bytes())


def cases(notices, queue, candidates):
    result = {}
    for number, (digest, status, count) in PINS.items():
        n = one((x for x in notices if x['id'] == number), 'notice')
        row = one(n['events'], 'event')
        q = one((x for x in queue if x['notice_id'] == number), 'queue')
        url = f'https://kovo.co.kr/news/official-notices/{number}'
        c = one((x for x in candidates if x['source_url'] == url), 'candidate')
        need(digest == n['html_sha256'] == c['source_body_sha256'] and n['source_url'] == q['source_url'] == url,
             'source')
        need(n['gender'] == '남' and n['team'] == c['team_as_published'] and
             row['event_id'] == q['event_id'] == f'{number}-01' and
             row['kind'] == c['kind'] == q['kind'] == ('free_agent' if status == 'FREE' else 'other_player_notice'),
             'classification')
        need(c['review_status'] == 'needs_review' and q['reason'] == 'not_verified', 'review_changed')
        need(row['player_name'] == c['name_as_published'] == q['name'], 'name_mismatch')
        names = [name.strip().removesuffix('(수련선수)').strip() for name in q['name'].split(',')]
        need(len(names) == count and len(set(names)) == count, 'count')
        for name in names:
            need(name and name not in result, 'ambiguous')
            result[name] = (TEAM_CODE_BY_NAME[n['team']], status, number)
    return result


def collect_history(names, snapshots, corrections):
    links, ids = defaultdict(set), defaultdict(set)
    count = 0
    revised = set()
    approved = {(r['team'], r['name'], r['old_id']): r['new_id'] for r in corrections}
    need(len(approved) == len(corrections), 'ambiguous_mapping')
    for clubs in snapshots:
        count += 1
        seen = set()
        for code, team in clubs.items():
            for player in team['players']:
                name = player['name']
                if name not in names:
                    continue
                need(name not in seen and names[name][0] == code, 'conflicting_team_or_name')
                seen.add(name)
                links[name].add(code)
                if player.get('playerId'):
                    raw = player['playerId']
                    current = approved.get((code, name, raw), raw)
                    if current != raw:
                        need(count > 1, 'old_id_in_current_roster')
                        revised.add(name)
                    ids[name].add(current)
    need(count > 0, 'history_empty')
    need(all(len(v) == 1 for v in ids.values()) and
         len(set().union(*ids.values())) == len(ids), 'conflicting_id')
    return count, set(links), set(ids), len(revised)


def history():
    def git(*args):
        return subprocess.check_output(['git', *args], cwd=ROOT, stderr=subprocess.DEVNULL)
    need(git('rev-parse', '--is-shallow-repository').strip() == b'false', 'full_history_required')
    head = git('rev-parse', 'HEAD').decode().strip()
    need(git('show', head + ':' + SEASON) == (ROOT / SEASON).read_bytes(), 'dirty_roster')
    for revision in git('rev-list', head, '--', SEASON).decode().splitlines():
        yield json.loads(git('show', revision + ':' + SEASON))


def compare(names, season, view, directory, teams, past):
    linked = set()
    official = set()
    for name, (code, status, number) in names.items():
        p = one((p for p in directory if p['name'] == name and p['teamCode'] == teams[code]), 'directory')
        key = p['playerCode']
        need(key and key not in official and p['status'] == [status], 'status')
        need(sum(1 for x in directory if x['playerCode'] == key) == 1, 'duplicate_profile')
        official.add(key)
        rows = [r for r in season[code]['players'] if r['name'] == name]
        if number in (158323, 158551):
            need(not rows and name not in past and p['backNumber'] == 0, 'recheck_history')
        else:
            row = one(rows, 'season')
            need(name in past and row.get('playerId') and row['position'] == p['position']
                 and row['number'] == p['backNumber'] and row['number'] not in view[code]['numbers'], 'season_link')
            linked.add(name)
    return len(linked)


# This is a bounded check of recent non-pinned postings, not a full archive scan.
LISTING = '/contents/news/official-notices?page=0&size=100&sort=order%2Cdesc&pinned=false'


def window(payload, start):
    page, rows = payload['page'], payload['content']
    need(page['number'] == 0 and page['size'] == 100 and len(rows) == min(100, page['totalElements'])
         and rows and len({r['id'] for r in rows}) == len(rows), 'listing_incomplete')
    dates = [datetime.fromisoformat(r['createdAt']) for r in rows]
    need(dates == sorted(dates, reverse=True) and dates[-1].date() < start, 'listing_window')
    return [(r['id'], r['createdAt']) for r, stamp in zip(rows, dates) if stamp.date() >= start]


def inspect_text(data, names, originals):
    number, stamp = data['id'], data['createdAt']
    if number in originals:
        need(normalize_detail(data) == originals[number], 'source_changed')
    title = korean_text(data['titles'], 'title')
    body = korean_text(data['bodies'], 'body')
    text = ''.join(html.unescape(re.sub('<[^>]*>', ' ', body)).split())
    need(text and title.strip(), 'missing_text')
    for name, (_, _, source) in names.items():
        if number != source and stamp >= originals[source]['published_at']:
            need(''.join(name.split()) not in ''.join(title.split()) + text, 'later_name_mention')


def active_check(names, teams, directory, clubs):
    need(set(clubs) == MEN_CODES, 'team_coverage')
    keys = set()
    for code, raw in clubs.items():
        for _, name, _, key in normalize(raw, teams[code]):
            need(key not in keys, 'duplicate_active_key')
            need(''.join(name.split()) not in names, 'active_name_match')
            keys.add(key)
    observed = set()
    for name, (code, status, _) in names.items():
        player = one((x for x in directory if x['name'] == name and x['teamCode'] == teams[code]), 'directory')
        key = player['playerCode']
        need(isinstance(key, str) and re.fullmatch(r'[0-9]{7}', key) and key not in observed, 'player_key')
        observed.add(key)
        need(player['status'] == [status] and key not in keys, 'active_key_match')
        need(sum(x['playerCode'] == key for x in directory) == 1, 'duplicate_profile')
    return len(keys)


def follow_up(fetch=request_json, get_detail=detail):
    notices = read(NOTICES + 'index.json')['notices']
    names = cases(notices, read(NOTICES + 'roster_review_queue.json')['blocked_events'],
                  read('data/player-updates/official_candidates.json')['candidates'])
    originals = {n['id']: n for n in notices if n['id'] in PINS}
    start = min(datetime.fromisoformat(n['published_at']).date() for n in originals.values())
    listing = fetch(LISTING)
    entries = window(listing, start)
    need(set(originals) <= {number for number, _ in entries}, 'missing_source')
    for number, stamp in entries:
        data = get_detail(number)
        need(data['id'] == number and data['createdAt'] == stamp, 'detail_mismatch')
        inspect_text(data, names, originals)
    teams = providers(read('data/kovo/vleague/2026-27/state_v1.json'))
    directory = fetch('/players?gender=MALE')
    clubs = {code: fetch('/teams/' + teams[code] + '/players') for code in sorted(MEN_CODES)}
    total = active_check(names, teams, directory, clubs)
    need(fetch(LISTING) == listing, 'listing_changed')
    return dict(review='HOLD', notices=len(originals), players=len(names), checked_texts=len(entries),
                latest_post=entries[0][0], teams=len(clubs), roster_rows=total, directory_rows=len(directory),
                later_mentions=0, active_matches=0, history='NOT_RUN')


def run(live):
    notices = read(NOTICES + 'index.json')['notices']
    names = cases(notices, read(NOTICES + 'roster_review_queue.json')['blocked_events'],
                  read('data/player-updates/official_candidates.json')['candidates'])
    corrections = verify_sources(ROOT)['id_corrections']
    count, past, identified, revised = collect_history(names, history(), corrections)
    need(past == identified, 'incomplete_id')
    result = dict(review='HOLD', notices=len(PINS), players=len(names), versions=count,
                  in_history=len(past), prior_corrections=revised, no_season_row=len(names)-len(past), official='NOT_RUN')
    if live:
        for n in notices:
            if n['id'] in PINS:
                need(normalize_detail(detail(n['id'])) == n, 'source_changed')
        teams = providers(read('data/kovo/vleague/2026-27/state_v1.json'))
        directory = request_json('/players?gender=MALE')
        result['season_only'] = compare(names, read(SEASON), read(OUTPUT)['teams'], directory, teams, past)
        result['official'] = 'MATCH'
    return result


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument('--follow-up', action='store_true', help='Check subsequent text and all active male squads without Git history')
    mode.add_argument('--live', action='store_true', help='Compare official public KOVO documents and directory')
    try:
        args = cli.parse_args()
        print(json.dumps(follow_up() if args.follow_up else run(args.live)))
    except Exception as exc:
        print(json.dumps(dict(review='HOLD', official='NOT_VERIFIED',
                             reason=str(exc) if type(exc) is ReviewHold else type(exc).__name__)))
        raise SystemExit(1)
