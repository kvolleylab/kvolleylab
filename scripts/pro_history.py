"""Persist dated KOVO facts separately from the frozen 450-event snapshot."""
import argparse
from collections import Counter
from datetime import date
import json
from pathlib import Path
import re
import subprocess

if __package__:
    from .kovo_team_roster_publish import normalize_name, POSITION_MAP, TEAM_CODE_BY_NAME
else:
    from kovo_team_roster_publish import normalize_name, POSITION_MAP, TEAM_CODE_BY_NAME

ROOT = Path(__file__).resolve().parents[1]
FILE = ROOT / 'data/timeline/pro-2026-27.json'
PREFIX = 'https://kovo.co.kr/news/official-notices/'
LABELS = {'registration':'선수 등록', 'foreign_or_asian_quota':'외국인·아시아쿼터 등록',
          'reinstatement':'복귀', 'transfer':'이적', 'position_change':'포지션 변경',
          'number_change':'등번호 변경'}


def position(value):
    raw = value.replace(' ', '')
    for name, code in POSITION_MAP.items():
        if raw in (name, code, f'{name}({code})'):
            return code
    return ''


def fact(row, notice, latest):
    season, team, number, name, pos, _, pid, _, registration, source, _ = row
    url = source if latest else registration
    club = notice['team']
    if (club not in TEAM_CODE_BY_NAME or url != PREFIX + str(notice['id'])
            or not re.fullmatch(r'\d+', str(notice['id'])) or notice['source_url'] != url
            or (latest and team != club)):
        return
    matches = [e for e in notice['players'] + notice['events']
               if normalize_name(name) in (normalize_name(e['player_name']),
                                           normalize_name(e.get('registered_name')))]
    if len(matches) != 1:
        return
    e = matches[0]
    kind = e.get('kind', 'registration')
    if e in notice['events']:
        if (e['season'] != season or e['gender'] != notice['gender'] or e['source_url'] != url
                or str(e['notice_id']) != str(notice['id']) or e['to_team'] not in ('', club)):
            return
        if (pid, name, club, number, notice['id'], kind) == (
                'KVL-P-001542', '이준', '대한항공', '13', 158242, 'other_player_notice'):
            kind = 'reinstatement'  # reviewed military return in the roster publisher
        elif e['confidence'] != 'high':
            return
    if kind not in LABELS or (not latest and kind not in ('registration','foreign_or_asian_quota','reinstatement')):
        return
    note = LABELS[kind]
    if kind == 'position_change':
        before, after = position(e['previous_position']), position(e['new_position'])
        if not before or not after or after != pos or before == after:
            return
        note += f' · {before} → {after}'
    elif kind == 'number_change':
        before, after = e['previous_number'], e['new_number']
        if not before.isdecimal() or not after.isdecimal() or after != number or before == after:
            return
        note += f' · {before} → {after}'
    elif kind == 'transfer':
        if e['from_team'] not in TEAM_CODE_BY_NAME or e['from_team'] == club or e['to_team'] != club:
            return
        note += ' · ' + e['from_team'] + ' → ' + club
    day = date.fromisoformat(notice['published_at'][:10]).isoformat()
    return dict(player_id=pid, event_id=f"{pid}-KOVO-{notice['id']}", event_type=kind,
                notice_date=day, team=club, note=note, source_ids=[str(notice['id'])])


def build(snapshot, notices, old):
    sources = {x['source_url']: x for x in notices}
    if len(sources) != len(notices) or set(snapshot) != {'M','W'}:
        raise ValueError('Invalid source set')
    ids = Counter(row[6] for rows in snapshot.values() for row in rows)
    events = {e['event_id']: e for e in old}
    if len(events) != len(old):
        raise ValueError('Duplicate history')
    held = 0
    for gender, rows in snapshot.items():
        if not rows:
            raise ValueError('Empty roster')
        for row in rows:
            pid = row[6]
            if not re.fullmatch(r'KVL-P-\d{6}', pid) or ids[pid] != 1 or row[0] != '2026-27':
                held += 1
                continue
            for url in dict.fromkeys(row[8:10]):
                n = sources.get(url)
                if not n or n['gender'] != {'M':'남','W':'여'}[gender]:
                    held += 1
                    continue
                event = fact(row,n,url == row[9])
                if not event:
                    held += 1
                    continue
                key = event['event_id']
                if key in events and events[key] != event:
                    raise ValueError('Changed historical evidence requires review: '+key)
                events[key] = event
    return sorted(events.values(),key=lambda e:(e['notice_date'],e['event_id'])), held


BASE = 'e34f5854c822d38935760533437b1b6f398469a5'
INDEX = 'data/kovo/official-notices/2026-27/index.json'


def revisions():
    paths = [f'data/competitions/v-league-{g}-2026-27/rosters.json' for g in ('men','women')]
    subprocess.run(['git','merge-base','--is-ancestor',BASE,'HEAD'],cwd=ROOT,check=True)
    return subprocess.check_output(['git','rev-list','--first-parent','--reverse',BASE+'..HEAD',
                                    '--',*paths],cwd=ROOT,text=True).splitlines()


def inputs(revision=None):
    snapshot = json.loads(subprocess.check_output(['node','scripts/pro_current_master.cjs'] + ([revision] if revision else []), cwd=ROOT))
    raw = (subprocess.check_output(['git','show',revision+':'+INDEX],cwd=ROOT)
           if revision else (ROOT/INDEX).read_bytes())
    notices = json.loads(raw)['notices']
    return snapshot, notices


def replay(approved):
    events = approved
    for rev in revisions():
        events, _ = build(*inputs(rev),events)
    return build(*inputs(),events)


def record(candidate):
    # Cache is only a review queue. Never use its contents for a public write.
    approved = json.loads(FILE.read_text())
    seen = {e['event_id'] for e in approved}
    events, held = replay(approved)
    pending = [e for e in events if e['event_id'] not in seen]
    candidate.parent.mkdir(parents=True, exist_ok=True)
    candidate.write_text(json.dumps(pending,ensure_ascii=False,indent=2)+'\n')
    print(f'KOVO timeline: {len(approved)} published baseline, {len(pending)} pending, {held} held')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--queue',type=Path)
    parser.add_argument('--prepare-review',action='store_true')
    args = parser.parse_args()
    if args.queue:
        if args.queue.resolve().is_relative_to(ROOT):
            parser.error('Queue must be outside checkout')
        record(args.queue)
        raise SystemExit
    if not args.prepare_review:
        parser.error('Use --queue or --prepare-review')
    old = json.loads(FILE.read_text()) if FILE.exists() else []
    events, held = replay(old)
    if not events:
        raise ValueError('No matches')
    if events != old:
        FILE.write_text(json.dumps(events,ensure_ascii=False,indent=2)+'\n')
    print(f'KOVO timeline: {len(events)} events, {len(events)-len(old)} added, {held} held')
