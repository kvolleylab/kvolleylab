"""Compare the two U-League display files against their own source snapshots."""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads((ROOT / path).read_bytes())


class UniversityProjections(unittest.TestCase):
    def compare(self, gender, records, teams, multiple):
        roster = read(f'data/competitions/university-league-{gender}-2026/rosters.json')
        self.assertEqual(len(roster), teams)
        self.assertEqual(len({x[0] for x in records}), len(records))
        self.assertEqual(sum('/' in x[-1] for x in records), multiple)
        expected = {pid: (school, number, name, birth, height, pos.split('/')[0])
                    for pid, school, number, name, birth, height, pos in records}
        schools = set()
        for team in roster.values():
            players = team['players']
            self.assertEqual(team['statusLabel'], f'팸플릿 등록 {len(players)}명 · Drive MASTER 검수 중')
            self.assertEqual(len({p['number'] for p in players}), len(players))
            names = {p['club']['name'] for p in players}
            self.assertEqual(len(names), 1)
            schools.update(names)
            for p in players:
                self.assertIn(p['playerId'], expected)
                self.assertEqual(expected.pop(p['playerId']), (
                    p['club']['name'], p['number'], p['name'], p['dob'], p['heightCm'], p['position']))
                self.assertEqual(p['name'], p['en'])
                self.assertEqual(p['volleybox'], '')
                self.assertIs(p['club']['confirmed'], True)
                self.assertEqual((p['club']['country'], p['club']['league']), ('대한민국', 'KUSF U-리그'))
        self.assertEqual(len(schools), teams)
        self.assertFalse(expected)

    def test_men(self):
        rows = []
        for p in read('data/master/player_master_229_v2.json'):
            roster = p['current_roster']
            rows.append((p['system']['player_id'], roster['school_name'], roster['jersey_number'],
                         p['identity']['name_ko'], p['identity']['birth_date'],
                         p['physical']['height_cm'], roster['position']))
        self.assertEqual(len(rows), 229)
        self.compare('men', rows, 15, 4)

    def test_women(self):
        data = read('data/domestic/university-u-league-women-2026.json')
        rows = [(p['id'], p['s'], p['n'], p['name'], p['dob'], p['h'], p['p']) for p in data['players']]
        self.assertEqual(len(rows), 75)
        self.assertEqual(data['count'], len(rows))
        self.compare('women', rows, 6, 9)
