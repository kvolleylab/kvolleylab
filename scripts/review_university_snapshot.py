"""Offline recheck with two private workbooks. Emit counts only, never save rows."""
from pathlib import Path
import argparse
import json
import sys
from hashlib import sha256

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from quality_audit.roster_source_v2 import common_xlsx
from quality_audit.roster_source_v2 import identity

MASTER = 'data/master/player_master_229_v2.json'
SOURCE = '76662d0ccb91598e4165b5fc9462c53ecfb6196db36b5d725bb5471fbeedbe4a'
TARGET = '9475d8c02e22b8a7988629a480d5d125f1506082801d5ac0fd40bef671284ac2'


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def review(common, roster):
    import openpyxl
    raw = (ROOT / MASTER).read_bytes()
    require(sha256(raw).hexdigest() == TARGET, 'Recheck changed catalog')
    require(sha256(roster.read_bytes()).hexdigest() == SOURCE, 'Recheck changed source')
    lookup = {r['id']: r for r in common_xlsx(common.read_bytes())['rows']}
    book = openpyxl.load_workbook(roster, read_only=True, data_only=True)
    try:
        rows = [r for r in book['전체_통합DB'].values if len(r) >= 19 and r[1] == '남대부']
    finally:
        book.close()
    source = {(r[3], r[6]): r for r in rows}
    catalog = json.loads(raw)
    require(len(catalog) == len(rows) == len(source) == 229, 'Roster coverage')
    corrections = {(r['player_id'], r['before'], r['after']) for r in
                   json.loads((ROOT / 'data/changelog/player_corrections_v1.json').read_bytes())}
    owner = (ROOT / 'docs/quality-audit/V2_APPROVED_SOURCE_CORRECTIONS_20261203.md').read_text(encoding='utf8')
    seen = set()
    totals = [0, 0, 0]
    for p in catalog:
        pid = p['system']['player_id']
        require(pid not in seen, 'Duplicate player')
        seen.add(pid)
        i, c, h = p['identity'], p['current_roster'], p['physical']
        require(lookup.get(pid) == identity(pid, i['name_ko'], i['birth_date']), 'Common identity')
        r = source.pop((c['school_name'], c['jersey_number']))
        require(r[16] == '검수완료', 'Unreviewed source')
        require((r[8], r[9], r[10], r[11], r[13]) == (i['birth_date'], c['grade'], c['position'],
                                                     h['height_cm'], c['previous_school']), 'Roster fields')
        if r[7] != i['name_ko']:
            if (pid, r[7], i['name_ko']) in corrections:
                totals[0] += 1
            else:
                require(pid in {'KVL-P-000009', 'KVL-P-000010', 'KVL-P-000165'} and
                        f"| {pid} | {i['name_ko']} | {i['birth_date']} |" in owner, 'Missing correction')
                totals[1] += 1
        if r[12] != h['weight_kg']:
            require(pid == 'KVL-P-000088' and r[12] == 130 and h['weight_kg'] is None,
                    'Unexpected weight difference')
            totals[2] += 1
        require(i['name_native'] == i['name_ko'] and not any(p['links'].values()), 'Identity fields')
        require(c['draft_eligible'] == (c['grade'] == 4) and
                all(c[k] == p['volleyball'][k] for k in ('position', 'grade', 'draft_eligible')), 'Derived fields')
    require(not source and totals == [5, 3, 1], 'Unexpected exception counts')
    print('229 identities verified, 5 logged and 3 owner-confirmed names, 1 withheld weight')


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('common', type=Path)
    cli.add_argument('roster', type=Path)
    args = cli.parse_args()
    review(args.common, args.roster)
