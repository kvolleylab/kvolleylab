#!/usr/bin/env python3
"""Apply only the three school identities confirmed by the owner on 2026-12-04.

Works on isolated repository copies only; no network, Drive or member writes.
The source pamphlet recorded Han Song-hyeon as OP. The owner's newer explicit
confirmation is OH; record this correction without rewriting the original PDF.
"""
import argparse
import base64
from copy import deepcopy
import gzip
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
BASELINE = 'f663ebe9b147c9f4c2a82504cd6702369a4b7773'
META = 'data/master/school_v2/meta.json'
FILES = tuple(f'data/master/school_v2/compact_{i:02d}.b64' for i in range(1, 5))
CONFIRMED = (
    ('KVL-P-000415', '왕한울', '왕한율', '2010-01-04', '설악중', 1, 'MB', 'IK', 'SCHOOL-IKSAN-2026-0311'),
    ('KVL-P-001305', '응승현', '옹승현', '2010-04-10', '경북대학교사범대학부설고등학교', 56, 'OH', 'PR', 'PRESIDENT-2026-0213'),
    ('KVL-P-001317', '한승헌', '한송현', '2010-01-15', '경북대학교사범대학부설고등학교', 13, 'OH', 'PR', 'PRESIDENT-2026-0225'),
)

def require(condition, code):
    if not condition:
        raise ValueError('SCHOOL_CORRECTION_' + code)

def git_read(root, path):
    return subprocess.check_output(['git', 'show', f'{BASELINE}:{path}'], cwd=root)

def decode(files):
    return json.loads(gzip.decompress(base64.b64decode(b''.join(files[p] for p in FILES), validate=True)))

def expected_files(root=ROOT):
    original = {p: git_read(root, p) for p in (META, *FILES)}
    meta = json.loads(original[META])
    require(meta['count'] == 1164 and meta['files'] == list(FILES), 'SOURCE_INVENTORY')
    rows = decode(original)
    require(len(rows) == 1164 and len({r[0] for r in rows}) == 1164, 'SOURCE_IDENTITIES')
    changed = deepcopy(rows)
    for player_id, before, after, dob, school, jersey, position, competition, source_id in CONFIRMED:
        found = [r for r in changed if r[0] == player_id]
        require(len(found) == 1, 'IDENTITY_COUNT')
        row = found[0]
        require((row[1], row[5], row[7], row[8], row[14]) ==
                (before, dob, school, jersey, competition), 'IDENTITY_PREIMAGE')
        require(len(row[15]) == 1 and row[15][0][1] == source_id and
                (row[15][0][2], row[15][0][3]) == (school, jersey), 'SOURCE_ROW_PREIMAGE')
        row[1] = after
        old_position = 'OP' if player_id == 'KVL-P-001317' else position
        require(row[10] == row[15][0][5] == old_position, 'POSITION_PREIMAGE')
        row[10] = row[15][0][5] = position
    payload = json.dumps(changed, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()
    encoded = base64.b64encode(gzip.compress(payload, compresslevel=9, mtime=0))
    expected = {META: original[META]}
    offset = 0
    for index, path in enumerate(FILES):
        end = offset + len(original[path]) if index < len(FILES) - 1 else len(encoded)
        expected[path] = encoded[offset:end]
        offset = end
    require(offset == len(encoded) and all(expected[p] for p in FILES), 'PARTITION')
    require(decode(expected) == changed, 'ROUND_TRIP')
    return original, expected

def verify(root=ROOT):
    root = Path(root)
    _, expected = expected_files(root)
    for path, raw in expected.items():
        require((root / path).read_bytes() == raw, 'POSTIMAGE:' + path)
    return {'status': 'PASS', 'baseline': BASELINE, 'rows': 1164, 'names': 3,
            'positions': 1, 'position_storage_fields': 2,
            'production_deployed': False,
            'sha256': {p: hashlib.sha256(raw).hexdigest() for p, raw in expected.items()}}

def apply(root=ROOT):
    root = Path(root)
    original, expected = expected_files(root)
    # Validate all files before writing any; a partial application may resume
    # only when every chunk is an exact preimage or exact postimage.
    for path, raw in original.items():
        require((root / path).read_bytes() in (raw, expected[path]), 'SOURCE_DRIFT:' + path)
    changed = []
    for path in FILES:
        target = root / path
        if target.read_bytes() != expected[path]:
            temporary = target.with_name(target.name + '.correction-tmp')
            temporary.write_bytes(expected[path])
            temporary.replace(target)
            changed.append(path)
    verify(root)
    return changed

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check', action='store_true')
    mode.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    changed = apply() if args.apply else []
    print(json.dumps(dict(verify(), changed_files=changed), ensure_ascii=False))
