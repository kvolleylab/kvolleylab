"""Read-only breakdown of unclassified player objects. Never grants publication."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from quality_audit.checks import security
from quality_audit.legacy_publication_v2 import has_existing_file_review, load_existing_reviews
from check_historical_links import timeline, UNIVERSITY, INTERNATIONAL, TIMELINE

INDEX = 'data/master/player_link_index_v1.json'
PRO = 'data/master/player_master_pro_vleague_2026_27_v1.json'


def objects(node):
    if isinstance(node, list):
        for child in node:
            yield from objects(child)
    if isinstance(node, dict):
        if ('player_id' in node or 'playerId' in node) and node.get('access_level', node.get('accessLevel')) is None:
            yield node
        for child in node.values():
            yield from objects(child)


def inventory(root):
    manifest = load_existing_reviews(root)
    paths = sorted(p.relative_to(root).as_posix() for p in (root / 'data').rglob('*.json'))
    scan, legacy = security(root, paths)
    if scan['outcome'] != 'PASS':
        raise ValueError('Resolve explicit publication failures before classification')
    counts = Counter()
    for rel in paths:
        file = root / rel
        if file.is_symlink() or not file.resolve().is_relative_to(root.resolve()):
            raise ValueError('Unsafe input')
        raw = file.read_bytes()
        items = list(objects(json.loads(raw)))
        if not items:
            continue
        counts['all'] += len(items)
        if has_existing_file_review(root, rel, manifest):
            counts['reviewed'] += len(items)
            continue
        ids = [o.get('player_id', o.get('playerId')) for o in items]
        digest = sha256(raw).hexdigest()
        record = manifest.get(rel)
        status = '미등록'
        if record is not None:
            status = '변경 검수 일치' if record.get('sha256') == digest else '해시 불일치'
        counts['pending'] += len(ids)
        counts['files'] += 1
        yield rel, len(ids), sum(v is None or v == '' for v in ids), status, digest
    if counts['all'] != legacy['count'] or counts['reviewed'] + counts['pending'] != legacy['count']:
        raise ValueError('Review coverage differs from security scan')


def alias_review(root):
    # Match a lookup to its original raw source. Do not merge namespaces or infer DOB.
    def read(path):
        return json.loads((root / path).read_bytes())
    sources = defaultdict(list)
    for path in (INTERNATIONAL, PRO):
        for obj in read(path):
            sources[obj['system']['player_id']].append((path, obj['identity']))
    index = read(INDEX)
    matched, missing_birth, people = Counter(), set(), set()
    for row in index.values():
        if set(row) != {'player_id', 'name', 'dob'} or not row['name']:
            raise ValueError('Unexpected lookup fields')
        pid = row['player_id']
        candidates = [(p, x) for p, x in sources.get(pid, [])
                      if row['name'] in (x['name_en'], x['name_native'], x['name_ko'])
                      and row['dob'] == x['birth_date']]
        if len(candidates) != 1:
            raise ValueError('Non-unique or unmatched identity')
        key = (candidates[0][0], pid)
        people.add(key)
        matched[key[0]] += 1
        if not row['dob']:
            missing_birth.add(key)
    return len(people), matched[PRO], matched[INTERNATIONAL], len(missing_birth)


def report(root):
    rows = sorted(inventory(root), key=lambda r: (-r[1], r[0]))
    people, pro, international, unknown = alias_review(root)
    events = timeline(*(json.loads((root / p).read_bytes()) for p in (UNIVERSITY, INTERNATIONAL, TIMELINE)))
    lines = ['# 공개 근거 추가 확인 목록', '',
             f'대상은 {len(rows)}개 파일, {sum(r[1] for r in rows):,}개 객체다. 같은 선수의 이력·검색어·여러 대회 기록이 각각 포함된다.',
             f'검색표에서 국내 프로 {pro}개와 국제 {international}개의 ID·표시명·생년월일 값이 원본 JSON과 일치한다. 원본별 고유 ID는 {people}개이며 생년월일 공란 {unknown}개를 포함한다.',
             f'선수 이력 {events}개의 원본 ID와 출처 연결을 확인했다. 공개 여부와 검색어의 실제 화면 동작은 별도다.', '',
             '변경 검수 일치는 변경 파일 목록에 등록된 해시와 같은 경우다. 전체 공개 승인으로 인정된 파일은 아래 표에서 제외했다. 공란은 null과 빈 문자열만 센다.', '',
             '| 파일 | 객체 | ID 공란 | 변경 검수 | SHA-256 |', '|---|---:|---:|---|---|']
    lines += [f'| `{p}` | {n} | {empty} | {status} | `{digest}` |' for p, n, empty, status, digest in rows]
    return '\n'.join(lines) + '\n'


if __name__ == '__main__':
    print(report(ROOT), end='')
