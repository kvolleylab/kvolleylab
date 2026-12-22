#!/usr/bin/env python3
"""Read-only 2026 audit. Never import provisional records into the master."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CURRENT = 'data/master/player_master_229_v2.json'
PROPOSAL = 'data/seed/player_master_registration_batch_univ_2026_v1.json'
PROPOSAL_SHA = 'c4d1117333c7d80a8ae5c1898f9e54d3a9e2786d714625a9b0039b4323a64845'
# The original archive now includes the reviewed #498 correction for KVL-P-000009.
ARCHIVES = {
    'data/master/player_master.json': 'ccfd05929791f9c74174573b84af0ad7432708c85441be0b761239dd694d82a6',
    'data/master/player_master_229_v1.json': 'e52f91c40f3df9c5daddeb986f4cfc84ea5b1e89fed03534843767380eed6b17',
}
SCHOOLS = {
    'INHA': '인하대학교', 'SKKU': '성균관대학교', 'HONGIK': '홍익대학교',
    'KYUNGHEE': '경희대학교', 'MYONGJI': '명지대학교', 'KYUNGIL': '경일대학교',
    'HONAM': '호남대학교', 'JOONGBU': '중부대학교', 'HANYANG': '한양대학교',
    'KYONGGI': '경기대학교', 'CHOSUN': '조선대학교', 'MOKPO': '국립목포대학교',
    'CHUNGNAM': '충남대학교', 'GYEONGSANG': '경상국립대학교', 'WOOSUK': '우석대학교',
}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def checked_file(root, path, digest):
    raw = (root / path).read_bytes()
    require(sha256(raw).hexdigest() == digest, 'Changed snapshot: ' + path)
    return json.loads(raw)


def ids(rows, start, end):
    actual = [r['system']['player_id'] for r in rows]
    require(actual == [f'KVL-P-{i:06d}' for i in range(start, end + 1)], 'ID sequence or count')
    return actual


def check_current(rows):
    ids(rows, 1, 229)
    slots, codes = set(), set()
    by_name = {name: key for key, name in SCHOOLS.items()}
    for row in rows:
        system, identity, roster = row['system'], row['identity'], row['current_roster']
        require((system['status'], system['data_confidence'], system['id_status']) ==
                ('active', 'reviewed', 'permanent'), 'Unverified identity')
        require(identity['name_ko'] and identity['nationality'] == 'KOR' and identity['birth_date']
                and row['physical']['height_cm'] is not None, 'Incomplete profile')
        code = system['display_code']
        require(code and code not in codes, 'Missing or duplicate display code')
        codes.add(code)
        school, number = roster['school_name'], roster['jersey_number']
        require(roster['season'] == 2026 and type(number) is int and (school, number) not in slots,
                'Season or duplicate jersey')
        slots.add((school, number))
        key = by_name.get(school)
        require(key and roster.get('school_code', key) == key
                and row['source_ids'] == [f'SRC-DOM-UNIV-2026-{key}-001'], 'School source')
    require({s for s, _ in slots} == set(SCHOOLS.values()), 'Missing school')


def compare_proposal(rows, proposed):
    # An ID collision is a diagnostic only. No row is returned for linking.
    current = {p['system']['player_id']: p for p in rows}
    ids(proposed, 17, 223)
    counts = Counter()
    for candidate in proposed:
        system = candidate['system']
        require((system['status'], system['data_confidence'], system['id_status']) ==
                ('pending_review', 'unreviewed', 'proposed'), 'Proposal status')
        review = candidate['registration_review']
        require(not candidate['identity']['birth_date'] and review['review_status'] == 'needs_review',
                'Proposal provenance')
        player = current[system['player_id']]
        if candidate['source_ids'] != player['source_ids']:
            counts['different_school'] += 1
        elif review['jersey_no'] != player['current_roster']['jersey_number']:
            counts['different_number'] += 1
        elif candidate['identity']['name_ko'] != player['identity']['name_ko']:
            counts['different_name'] += 1
        else:
            counts['same_fields_unverified'] += 1
    return dict(counts)


def audit(root, *, private_root=None):
    rows = json.loads((root / CURRENT).read_bytes())
    check_current(rows)
    for path, digest in ARCHIVES.items():
        ids(checked_file(root, path, digest), 1, 127)
    if private_root is None:
        return dict(player_count=len(rows), schools=len(SCHOOLS), archives_checked=len(ARCHIVES),
                    proposal_check='Separate private replay')
    proposed = checked_file(private_root, PROPOSAL, PROPOSAL_SHA)
    return dict(player_count=len(rows), schools=len(SCHOOLS), first_id=rows[0]['system']['player_id'],
                last_id=rows[-1]['system']['player_id'],
                archives_checked=len(ARCHIVES), proposed_count=len(proposed),
                proposal_review_only=compare_proposal(rows, proposed))


if __name__ == '__main__':
    try:
        print(json.dumps(audit(ROOT), indent=2))
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        raise SystemExit('University audit failed: ' + str(exc)) from None
