"""Read-only rehearsal for the September school merge. No writes or release grants.

Run locally with three approved workbook copies. Never upload the workbooks.
The old compact loader derives name_original from the current name. Retain
event-level provenance separately in memory and report losses before any edit.
"""
import argparse
from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

from apply_school_corrections_v1 import FILES, META, ROOT, decode
from quality_audit.roster_source_v2 import common_xlsx

DIGESTS = {
    'merge': '3cb24d04ba21dfa8113a5c4dadca4bf36c00fac5967842c2b54bcdad6e0c49f7',
    'before': '0877ca72e4e4e27a95a79dd63929c9bcd7ae862921228a5592f82d3dcbe8f33d',
    'current': 'fd8ffa4b75369041a148ae8aa3834b436f08d27f09e8d281ed56dac76546150a',
}
CODES = {'SP': '춘계', 'IK': '익산', 'PR': '대통령배', 'IB': 'IBK'}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def read_snapshot(path, kind):
    with Path(path).open('rb') as file:
        data = file.read(2_000_001)
    require(sha256(data).hexdigest() == DIGESTS[kind], 'SNAPSHOT_CHANGED')
    return data


def by_id(records):
    result = {r['id']: r for r in records}
    require(len(result) == len(records), 'DUPLICATE_MASTER_ID')
    return result


def rehearse(rows, pairs, logs, previous, active, international):
    # No name-based automatic merges. The explicitly approved pairs are the only input.
    catalog = {r[0]: r for r in rows}
    require(len(catalog) == len(rows) and all(len(r) == 16 for r in rows), 'SCHOOL_ROWS')
    aliases = {r[5]: r[3] for r in pairs}
    targets = set(aliases.values())
    require(pairs and len(aliases) == len(targets) == len(pairs)
            and targets.isdisjoint(aliases), 'AMBIGUOUS_PAIR')
    require(set(aliases) | targets <= set(catalog) & set(previous), 'MISSING_PREIMAGE')
    require(set(aliases).isdisjoint(active) and targets <= set(active), 'ACTIVE_ID')
    history = {(r[0], r[3]): r for r in logs}
    require(len(history) == len(logs) == len({(r[0], r[1]) for r in logs}), 'DUPLICATE_LOG')
    for event, _, old, target, _, _, _, name, action in logs:
        require(event in set(CODES.values()) | {'CBS'} and target in targets
                and aliases.get(old, old) == target and active[target]['name'] == name
                and action == 'ID/표준명 통합', 'LOG_PAIR')
    for _, school, dob, target, name, old, old_name, _, state in pairs:
        a, b = catalog[old], catalog[target]
        require(state == '통합완료' and school in (a[7], b[7]) and a[3:7] == b[3:7]
                and dob and previous[old]['dob'] == previous[target]['dob'] == a[5]
                == dob == active[target]['dob'], 'IDENTITY')
        require(a[1] == previous[old]['name'] == old_name
                and b[1] == active[target]['name'] == name and active[target]['reviewed'],
                'UNREVIEWED_NAME')
    # Keep the old ID, original display spelling and complete event tuple.
    # Source row alone is not unique when IBK omits the source ID.
    grouped, before, seen = {}, Counter(), set()
    name_loss = source_diff = 0
    for line in rows:
        pid, name = line[:2]
        dest = aliases.get(pid, pid)
        require(line[-1], 'NO_HISTORY')
        for event in line[-1]:
            require(len(event) == 10 and event[0] in CODES, 'EVENT_FORMAT')
            record = (pid, name, tuple(event))
            before[record] += 1
            grouped.setdefault(dest, []).append(record)
            if dest not in targets:
                continue
            key = (CODES[event[0]], dest)
            require(key not in seen and key in history and history[key][2] == pid, 'EVENT_LOG')
            seen.add(key)
            name_loss += name != catalog[dest][1]
            source_diff += name != history[key][4]
    require(seen == {key for key in history if key[0] != 'CBS'}, 'LOG_COVERAGE')
    require(Counter(item for group in grouped.values() for item in group) == before
            and set(grouped) == set(catalog) - set(aliases), 'HISTORY_LOSS')
    return dict(mode='REVIEW_ONLY', pairs=len(pairs), school_before=len(rows),
                grouped_count=len(grouped), preserved_events=sum(before.values()),
                unaffected=len(rows) - 2*len(pairs), linked_events=len(seen),
                cbs_outside_scope=len(history) - len(seen), old_id_collisions=len(international & set(aliases)),
                target_id_collisions=len(international & targets), compact_name_changes=name_loss,
                spelling_differences=source_diff)


def inspect(args):
    import openpyxl
    book = openpyxl.load_workbook(BytesIO(read_snapshot(args.merge, 'merge')), read_only=True)
    try:
        pairs = list(book['ID통합완료_33'].values)[3:]
        logs = list(book['대회반영로그_112'].values)[3:]
    finally:
        book.close()
    masters = [by_id(common_xlsx(read_snapshot(getattr(args, k), k), namespace='P')['rows'])
               for k in ('before', 'current')]
    meta = json.loads((ROOT / META).read_bytes())
    require(meta['files'] == list(FILES), 'PARTS')
    rows = decode({f: (ROOT / f).read_bytes() for f in FILES})
    require(len(rows) == meta['count'], 'COUNT')
    intl = json.loads((ROOT / 'data/master/player_master_international_v1.json').read_bytes())
    return rehearse(rows, pairs, logs, *masters, {r['system']['player_id'] for r in intl})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for label in DIGESTS:
        parser.add_argument('--' + label, required=True, type=Path)
    try:
        result = inspect(parser.parse_args())
    except Exception as error:
        # Private workbook values and even their paths must stay out of logs.
        raise SystemExit('Review incomplete: ' + type(error).__name__) from None
    print(json.dumps(result, sort_keys=True))
