"""Offline diagnostic only. Input files stay outside the checkout. Print counts only."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from quality_audit.roster_source_v2 import (common_xlsx, compare_identities, local_census,
                                            national_sheet, pro_sheet, require)
from review_school_consolidation import inspect, read_snapshot

FIELDS = ('total', 'matched', 'missing', 'conflicts', 'unknown_dob', 'unreviewed')


def breakdown(rows, sources):
    result = {}
    for name in sorted({r['source'] for r in rows}):
        group = [r for r in rows if r['source'] == name]
        if name not in sources:
            result[name] = dict(total=len(group), unavailable=len(group))
            continue
        _, counts = compare_identities(group, sources)
        require(sum(counts[k] for k in FIELDS[1:]) == len(group), 'COVERAGE')
        result[name] = {k: counts[k] for k in FIELDS}
    return result


def check_retired(school, common, pairs):
    ids = {r['id'] for r in school}
    active = {r['id'] for r in common}
    old = {p[5] for p in pairs}
    targets = {p[3] for p in pairs}
    require(len(old) == len(targets) == len(pairs) == 33 and ids - active == old
            and targets <= ids & active, 'UNEXPLAINED_SCHOOL_ID')
    return len(old)


def review(args):
    import openpyxl
    school_review = inspect(args)
    rows, counts = local_census(ROOT)
    sources = {'common': common_xlsx(read_snapshot(args.current, 'current'))}
    for alias, path, reader in [('national', args.national, national_sheet),
                                ('pro-men', args.men, pro_sheet), ('pro-women', args.women, pro_sheet)]:
        sources[alias] = reader(json.loads(path.read_bytes()))
    offset = 0
    for path, count in counts.items():
        if path == 'data/master/school_v2/meta.json':
            school = rows[offset:offset + count]
        offset += count
    from io import BytesIO
    book = openpyxl.load_workbook(BytesIO(read_snapshot(args.merge, 'merge')), read_only=True)
    try:
        pairs = list(book['ID통합완료_33'].values)[3:]
    finally:
        book.close()
    retired = check_retired(school, sources['common']['rows'], pairs)
    return dict(mode='REVIEW_ONLY', occurrences=len(rows), distinct_ids=len({r['id'] for r in rows}),
                groups=breakdown(rows, sources), school_missing_explained=retired,
                preserved_events=school_review['preserved_events'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('merge', 'before', 'current', 'national', 'men', 'women'):
        parser.add_argument('--' + arg, type=Path, required=True)
    try:
        print(json.dumps(review(parser.parse_args()), sort_keys=True))
    except Exception as error:
        raise SystemExit('Review incomplete: ' + type(error).__name__) from None
