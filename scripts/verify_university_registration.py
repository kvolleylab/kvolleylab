"""Read-only replay checks for two completed 2026 university imports."""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHOOLS = {'skku': (17, 32, '성균관대학교'), 'kyungil': (79, 95, '경일대학교')}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def index(rows, first, last):
    ids = [row['system']['player_id'] for row in rows]
    require(ids == [f'KVL-P-{n:06d}' for n in range(first, last + 1)],
            f'Invalid ID sequence or size ({first}..{last})')
    for row in rows:
        system = row['system']
        require((system['status'], system['data_confidence'], system['id_status'])
                == ('active', 'reviewed', 'permanent'), 'Unexpected registration status')
    return dict(zip(ids, rows))


def verify(school, master, website, batch):
    first, last, name = SCHOOLS[school]
    require(len(master) >= last, 'Missing registered range')
    existing = index(master, 1, len(master))
    published = index(website, 1, 229)
    expected = index(batch, first, last)
    for pid, seed in expected.items():
        current = published[pid]
        require(current['current_roster']['school_name'] == name, f'{pid} school conflict')
        require(seed['source_ids'] and all(s.startswith(f'SRC-DOM-UNIV-2026-{school.upper()}-')
                                          for s in seed['source_ids']), f'{pid} source conflict')
        identity = seed['identity'].copy()
        physical = seed['physical'].copy()
        # Owner review, docs/PLAYER_NAME_REVIEW_20261024.md
        if pid == 'KVL-P-000083':
            for key in ('name_ko', 'name_native'):
                require(identity[key] in ('문민혁', '옹민혁'), f'{pid} unexpected seed name')
                identity[key] = '옹민혁'
        # docs/validation/kyungil_player_batch_validation_v1.md flags the historical outlier.
        if pid == 'KVL-P-000088':
            require(physical['weight_kg'] in (130, None), f'{pid} weight needs review')
            physical['weight_kg'] = None
        for target in (existing[pid], current):
            require(target['identity'] == identity and target['physical'] == physical
                    and target['source_ids'] == seed['source_ids'] and target['links'] == seed['links'],
                    f'{pid} reviewed registration conflict')
    return len(expected)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('school', choices=SCHOOLS)
    school = parser.parse_args().school

    def read(path):
        return json.loads((ROOT / 'data' / path).read_text(encoding='utf-8'))

    count = verify(school, read('master/player_master.json'), read('master/player_master_229_v2.json'),
                   read(f'seed/player_master_registration_batch_{school}_2026_v1.json'))
    print(f'{school}: {count} registrations verified, no writes')


if __name__ == '__main__':
    main()
