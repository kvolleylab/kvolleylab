#!/usr/bin/env python3
"""Compile the reviewed public projection; never edit a MASTER or a member row."""
import argparse
import base64
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = 'config/quality-audit/player-corrections-v2.json'
OUTPUT = 'assets/js/player-source-corrections-v2.js'


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def compile_registry(root=ROOT):
    registry = json.loads((root / REGISTRY).read_text())
    assert registry['schema_version'] == 2
    assert registry['status'] == 'review_candidate_not_deployed'
    for path, sha in registry['original_files'].items():
        assert hashlib.sha256((root / path).read_bytes()).hexdigest() == sha, 'Original source changed: ' + path
    rows = registry['id_corrections']
    assert len(rows) == 32 and len({r['old_id'] for r in rows}) == 32
    assert len({r['new_id'] for r in rows}) == 32
    reserved = set()
    for path in subprocess.check_output(['git', 'ls-files', '-z', 'data', 'players.json'], cwd=root).decode().split('\0'):
        if path and (root / path).is_file():
            reserved.update(re.findall(rb'KVL-P-\d{6}', (root / path).read_bytes()))
    school = json.loads((root / 'data/master/school_v2/meta.json').read_text())
    compact = json.loads(gzip.decompress(base64.b64decode(''.join((root / f).read_text() for f in school['files']))))
    assert len(compact) == school['count']
    reserved.update(row[0].encode() for row in compact)
    assert not any(r['new_id'].encode() in reserved for r in rows), 'New ID already reserved in source data'
    for r in rows:
        assert re.fullmatch(r'KVL-P-\d{6}', r['new_id']) and r['new_id'] > 'KVL-P-001816'
        source = json.loads((root / r['source']).read_text())
        found = [p for p in source if p['system']['player_id'] == r['old_id']]
        assert len(found) == 1 and digest(found[0]) == r['row_sha256']
        p = found[0]
        assert (p['identity']['name_ko'], p['identity']['birth_date'] or None, p['identity']['gender']) == (r['name'], r['dob'], r['gender'])
        assert (p['current_roster']['team_code'], p['current_roster']['jersey_number'], p['source_ref']['registration_source']) == (r['team'], r['number'], r['registration_source'])
    for r in registry['name_corrections']:
        found = [p for p in json.loads((root / r['source']).read_text()) if p['system']['player_id'] == r['id']]
        assert len(found) == 1 and digest(found[0]) == r['row_sha256']
        assert (found[0]['identity']['name_ko'], found[0]['identity']['birth_date']) == (r['before'], r['dob'])
    # External rows, private names and member records are deliberately absent.
    public = {k: registry[k] for k in ('schema_version', 'id_corrections', 'name_corrections')}
    template = (root / 'scripts/player-source-corrections-v2.template.js').read_text()
    assert template.count('/* REGISTRY */') == 1
    return template.replace('/* REGISTRY */', json.dumps(public, ensure_ascii=False, separators=(',', ':')))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    expected = compile_registry()
    if args.check:
        assert (ROOT / OUTPUT).read_text() == expected, 'Compiled public projection is stale'
    else:
        (ROOT / OUTPUT).write_text(expected)
    print('PLAYER_CORRECTIONS_OK: 32 identity splits, 3 names, original hashes unchanged')
