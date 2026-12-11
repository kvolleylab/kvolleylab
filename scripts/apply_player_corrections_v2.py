#!/usr/bin/env python3
"""Apply/check the owner's 32 ID + 3 name exception in an isolated checkout.

No Drive, database, Git ref, history or private-storage writes. The complete
preimage is pinned in Git; only the reviewed fields and public references vary.
"""
import argparse
import base64
from copy import deepcopy
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess

from kovo_team_roster_publish import TEAM_CODE_BY_NAME, new_player
from kovo_verify_roster_contracts import make_entry, reviewed_return

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = 'config/quality-audit/player-corrections-v2.json'
BASELINE = '22cc3df84997b619eebfa062bf6ebbf4df968a60'
PRO = 'data/master/player_master_pro_vleague_2026_27_v1.json'
UNIVERSITY = 'data/master/player_master_229_v2.json'
ROSTER = 'data/competitions/v-league-men-2026-27/rosters.json'
LINKS = 'data/master/player_link_index_v1.json'
EDITABLE = (PRO, UNIVERSITY, ROSTER, LINKS)
STATUS = 'branch_source_corrected_not_deployed'
ROSTER_REFERENCE_COMMIT = '6eecc1ee215c090f8a3d356cadfde5ba1daf6b18'
ROSTER_PREVIOUS_MAIN = '7613fd6ccd60c3d5df56a281de56b5eec57ca758'


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                            separators=(',', ':'), allow_nan=False).encode())


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode()


def baseline_bytes(root, path):
    raw = subprocess.check_output(['git', 'show', f'{BASELINE}:{path}'], cwd=root)
    if path != ROSTER:
        return raw
    # Copy only the independently observed main note change. The earlier
    # reviewed Kim Young-tae position/notice correction must not be reverted.
    previous = json.loads(subprocess.check_output(['git', 'show', f'{ROSTER_PREVIOUS_MAIN}:{path}'], cwd=root))
    current = json.loads(subprocess.check_output(['git', 'show', f'{ROSTER_REFERENCE_COMMIT}:{path}'], cwd=root))
    expected = deepcopy(previous)
    row = current['KAL']['players'][9]
    require((row['name'], row['number']) == ('이준', 13), 'REFERENCE_NOTE_IDENTITY')
    expected['KAL']['players'][9]['sourceNote'] = row['sourceNote']
    require(expected == current, 'REFERENCE_OTHER_MAIN_CHANGE')
    original = json.loads(raw)
    require(original['KAL']['players'][9] == previous['KAL']['players'][9], 'REFERENCE_NOTE_PREIMAGE')
    original['KAL']['players'][9]['sourceNote'] = row['sourceNote']
    return encoded(original)


def require(condition, code):
    if not condition:
        raise ValueError('PLAYER_CORRECTION_' + code)


def replace_one(text, old, new):
    require(text.count(old) == 1, 'NONUNIQUE_FIELD_PREIMAGE')
    return text.replace(old, new, 1)


def replace_name(text, field, before, after):
    for ascii_only in (False, True):
        for colon in (': ', ':'):
            old = json.dumps(field) + colon + json.dumps(before, ensure_ascii=ascii_only)
            if old in text:
                new = json.dumps(field) + colon + json.dumps(after, ensure_ascii=ascii_only)
                return replace_one(text, old, new)
    raise ValueError('PLAYER_CORRECTION_NAME_TOKEN_MISSING')


def expected_sources(root=ROOT, registry=None):
    root = Path(root)
    registry = registry or json.loads((root / REGISTRY).read_text())
    approved = json.loads(baseline_bytes(root, REGISTRY))
    require(registry.get('schema_version') == approved['schema_version'] == 2, 'SCHEMA_VERSION')
    require(registry.get('source_commit') == approved['source_commit'], 'SOURCE_COMMIT')
    require(registry.get('status') == STATUS, 'APPROVAL_STATUS')
    require(registry.get('reference_note_sync') == {
        'commit': ROSTER_REFERENCE_COMMIT, 'previous_main': ROSTER_PREVIOUS_MAIN,
        'path': ROSTER, 'field': 'KAL.players[9].sourceNote',
    },
            'REFERENCE_BASE_COMMIT')
    require(registry.get('branch_source_approval') == {
        'confirmed_at': '2026-12-03', 'baseline_commit': BASELINE,
        'id_pairs_confirmed_different': 32, 'name_corrections_confirmed': 3,
        'scope': 'isolated_git_branch_only', 'drive_write_authorized': False,
        'member_write_authorized': False, 'production_authorized': False,
    }, 'APPROVAL_SCOPE')
    require(registry['original_files'] == approved['original_files'], 'BASELINE_HASH_CONTRACT')
    # Adding a digest cannot expand the set of owner-reviewed identities.
    for key in ('id_corrections', 'name_corrections'):
        actual = [{k: v for k, v in row.items() if k != 'corrected_row_sha256'}
                  for row in registry[key]]
        require(actual == approved[key], 'APPROVED_MAPPING_CHANGED')
    original = {p: baseline_bytes(root, p) for p in set(EDITABLE) | set(approved['original_files'])}
    require(registry.get('reference_original_files') == {p: sha256(original[p]) for p in (ROSTER, LINKS)},
            'REFERENCE_PREIMAGE_DIGEST')
    for path, expected in approved['original_files'].items():
        require(sha256(original[path]) == expected, 'BASELINE_HASH')
    source = {p: json.loads(raw) for p, raw in original.items()}
    output = deepcopy(source)
    pro_text, uni_text = original[PRO].decode(), original[UNIVERSITY].decode()
    by_old = {r['old_id']: r for r in registry['id_corrections']}
    require(len(by_old) == len(registry['id_corrections']) == 32, 'ID_COUNT')
    new_ids = [r['new_id'] for r in registry['id_corrections']]
    require(len(set(new_ids)) == 32, 'DUPLICATE_NEW_ID')
    for r in registry['id_corrections']:
        found = [p for p in output[PRO] if p['system']['player_id'] == r['old_id']]
        require(len(found) == 1 and digest(found[0]) == r['row_sha256'], 'PRO_PREIMAGE')
        p = found[0]
        require('legacy_player_id' not in p['system'], 'LEGACY_FIELD_EXISTS')
        p['system'].update(player_id=r['new_id'], legacy_player_id=r['old_id'])
        pro_text = replace_one(pro_text, '"player_id": ' + json.dumps(r['old_id']),
                               '"player_id": ' + json.dumps(r['new_id']) +
                               ',\n      "legacy_player_id": ' + json.dumps(r['old_id']))
    for r in registry['name_corrections']:
        found = [p for p in output[UNIVERSITY] if p['system']['player_id'] == r['id']]
        require(len(found) == 1 and digest(found[0]) == r['row_sha256'], 'NAME_PREIMAGE')
        p = found[0]
        for field in ('name_ko', 'name_native'):
            if p['identity'].get(field) == r['before']:
                p['identity'][field] = r['after']
                uni_text = replace_name(uni_text, field, r['before'], r['after'])
    seen = set()
    for team, roster in output[ROSTER].items():
        for p in roster['players']:
            r = by_old.get(p.get('playerId'))
            if not r:
                continue
            require(r['old_id'] not in seen and (p['name'], p.get('dob') or None,
                    team, p['number'], p['registrationSource']) ==
                    (r['name'], r['dob'], r['team'], r['number'], r['registration_source']),
                    'ROSTER_PREIMAGE')
            require('legacyPlayerId' not in p, 'ROSTER_LEGACY_FIELD_EXISTS')
            seen.add(r['old_id'])
            p.update(playerId=r['new_id'], legacyPlayerId=r['old_id'])
    require(seen == set(by_old), 'ROSTER_COVERAGE')
    pro_before = {p['system']['player_id']: p for p in source[PRO]}
    normalize = lambda s: re.sub(r'[\s-]+', '', s.casefold())
    linked, link_count = set(), 0
    for key, row in output[LINKS].items():
        r = by_old.get(row.get('player_id'))
        if not r:
            continue
        identity = pro_before[r['old_id']]['identity']
        names = {normalize(identity.get(k, '')) for k in ('name_ko', 'name_en', 'name_native')} - {''}
        require(normalize(key) in names and normalize(row['name']) in names and
                (row.get('dob') or None) == r['dob'], 'LINK_IDENTITY_MISMATCH')
        row['player_id'] = r['new_id']
        linked.add(r['old_id'])
        link_count += 1
    require(linked == set(by_old) and link_count == 64, 'LINK_COVERAGE')
    expected = {PRO: pro_text.encode(), UNIVERSITY: uni_text.encode(),
                ROSTER: encoded(output[ROSTER]), LINKS: encoded(output[LINKS])}
    for path, raw in expected.items():
        require(json.loads(raw) == output[path], 'UNEXPECTED_FIELD_CHANGE')
    for key, field, source_path in (('id_corrections', 'new_id', PRO),
                                    ('name_corrections', 'id', UNIVERSITY)):
        for r in registry[key]:
            p = next(p for p in output[source_path] if p['system']['player_id'] == r[field])
            require(r.get('corrected_row_sha256') == digest(p), 'CORRECTED_ROW_DIGEST')
    require(registry.get('corrected_files') == {p: sha256(raw) for p, raw in expected.items()},
            'CORRECTED_FILE_DIGEST')
    return expected, original


def verify_reserved(root, registry):
    root = Path(root)
    reserved = set()
    for path in subprocess.check_output(['git', 'ls-files', '-z', 'data', 'players.json'], cwd=root).decode().split('\0'):
        if path and path not in EDITABLE and (root / path).is_file():
            reserved.update(re.findall(rb'KVL-P-\d{6}', (root / path).read_bytes()))
    school = json.loads((root / 'data/master/school_v2/meta.json').read_text())
    compact = json.loads(gzip.decompress(base64.b64decode(''.join((root / f).read_text() for f in school['files']))))
    require(len(compact) == school['count'], 'COMPRESSED_SCHOOL_COUNT')
    reserved.update(row[0].encode() for row in compact)
    require(not any(r['new_id'].encode() in reserved for r in registry['id_corrections']), 'ID_USED_ELSEWHERE')


RETURN_INDEX = 'data/kovo/official-notices/2026-27/index.json'
RETURN_NOTICES = {159303, 159395, 159741, 159851}
RETURN_ROSTER_SHA256 = '441e05598d212293e2c6c11679910f3fb3c2212f5804e21ddf257a9a12923f2a'


def verified_return_roster(root, corrected):
    """Replay the four dated registrations on the exact approved identity postimage."""
    roster = json.loads(corrected)
    notices = json.loads((root / RETURN_INDEX).read_text())['notices']
    selected = [notice for notice in notices if notice['id'] in RETURN_NOTICES]
    require(sorted(n['id'] for n in selected) == sorted(RETURN_NOTICES), 'RETURN_NOTICE_COVERAGE')
    for notice in selected:
        events = notice['events']
        require(len(events) == 1 and reviewed_return(notice, events[0], '2026-12-10'),
                'RETURN_NOTICE_CHANGED')
        event = dict(events[0], kind='registration')
        team = roster[TEAM_CODE_BY_NAME[notice['team']]]
        player = new_player(make_entry(event, notice['team']), team['sourceId'])
        team['players'].append(player)
        team['players'].sort(key=lambda row: (int(row['number']), row['name']))
        if player['registrationDate'] > team['asOf']:
            team.update(asOf=player['registrationDate'], sourceUrl=player['registrationSource'])
    player = next(p for p in roster['KAL']['players'] if p.get('playerId') == 'KVL-P-001542')
    suffix = ' 최신 공시가 검토 대기 상태여서 마지막 검증 명단을 유지합니다.'
    note = player['sourceNote']
    require(note.endswith(suffix * 42) and note.count(suffix) == 42, 'RETURN_NOTE_PREIMAGE')
    player['sourceNote'] = note.removesuffix(suffix * 42) + suffix
    actual = (root / ROSTER).read_bytes()
    # Restore the former string in memory to verify the original byte-level seal.
    new_string = json.dumps(player['sourceNote'], ensure_ascii=False).encode()
    old_string = json.dumps(note, ensure_ascii=False).encode()
    require(actual.count(new_string) == 1 and
            sha256(actual.replace(new_string, old_string, 1)) == RETURN_ROSTER_SHA256 and
            json.loads(actual) == roster,
            'CORRECTED_SOURCE_CHANGED:' + ROSTER)
    return actual


def verify_sources(root=ROOT, *, historical=False):
    root = Path(root)
    registry = json.loads((root / REGISTRY).read_text())
    expected, original = expected_sources(root, registry)
    if not historical:
        expected[ROSTER] = verified_return_roster(root, expected[ROSTER])
    for path in registry['original_files']:
        if path not in EDITABLE:
            require((root / path).read_bytes() == original[path], 'PROTECTED_SOURCE_CHANGED')
    for path, raw in expected.items():
        require((root / path).read_bytes() == raw, 'CORRECTED_SOURCE_CHANGED:' + path)
    verify_reserved(root, registry)
    return registry


def apply(root=ROOT):
    root = Path(root)
    registry = json.loads((root / REGISTRY).read_text())
    expected, original = expected_sources(root, registry)
    historical = (root / ROSTER).read_bytes() in (original[ROSTER], expected[ROSTER])
    if not historical:
        expected[ROSTER] = verified_return_roster(root, expected[ROSTER])
    verify_reserved(root, registry)
    # Validate every preimage before the first write. Repeating the same plan is a no-op.
    for path, raw in expected.items():
        require((root / path).read_bytes() in (original[path], raw), 'APPLY_SOURCE_DRIFT:' + path)
    for path in registry['original_files']:
        if path not in EDITABLE:
            require((root / path).read_bytes() == original[path], 'PROTECTED_SOURCE_CHANGED')
    changed = []
    for path, raw in expected.items():
        target = root / path
        if target.read_bytes() != raw:
            temporary = target.with_name(target.name + '.correction-tmp')
            temporary.write_bytes(raw)
            temporary.replace(target)
            changed.append(path)
    verify_sources(root, historical=historical)
    return changed


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check', action='store_true')
    mode.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    changed = apply() if args.apply else []
    if args.check:
        verify_sources()
    print(json.dumps({'status': 'PASS', 'ids': 32, 'names': 3, 'public_link_entries': 64,
                      'changed_files': changed, 'production_deployed': False}))
