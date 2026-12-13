"""Read-only triage of five unresolved notices. Never grants a review or writes a ledger."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import subprocess

from apply_player_corrections_v2 import verify_sources
from kovo_club_collect import providers
from kovo_official_notices import detail, normalize_detail, request_json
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
    cli.add_argument('--live', action='store_true', help='Compare official public KOVO documents and directory')
    try:
        print(json.dumps(run(cli.parse_args().live)))
    except Exception as exc:
        print(json.dumps(dict(review='HOLD', official='NOT_VERIFIED',
                             reason=str(exc) if type(exc) is ReviewHold else type(exc).__name__)))
        raise SystemExit(1)
