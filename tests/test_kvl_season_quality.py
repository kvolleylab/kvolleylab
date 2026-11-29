"""Offline season identity regressions, not proof of future live operation."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from scripts.quality_audit import checks


def package(season='2027-28', gender='men'):
    division = 'M' if gender == 'men' else 'W'
    slug = f'v-league-{gender}-{season}'
    config = {'slug': slug, 'schemaVersion': 2, 'competition': {
        'competitionId': f'KVL-COMP-VLEAGUE-{division}-{season}',
        'season': season, 'gender': gender}}
    game = {'id': f'VL{season[2:4]}{season[-2:]}-{division}-001',
            'date': season[:4] + '-11-01', 'time': '19:00', 'stage': '1라운드',
            'home': {'code': 'H'}, 'away': {'code': 'A'}, 'status': 'scheduled'}
    data = {'participants': [{'code': 'H', 'name': 'Home'}, {'code': 'A', 'name': 'Away'}],
            'matches': [game], 'standings': {'rows': []}}
    return config, data


class SeasonQuality(unittest.TestCase):
    def rules(self, config, data):
        return {f['rule'] for f in checks.matches(config, data, 'candidate')['findings']}

    def test_current_and_future_packages_pass_without_mutating_archived_season(self):
        packages = [package(season, gender) for season in ('2026-27', '2027-28')
                    for gender in ('men', 'women')]
        before = deepcopy(packages)
        for c, d in packages:
            self.assertEqual(checks.matches(c, d, 'candidate')['outcome'], 'PASS')
        self.assertEqual(checks.competition_links(packages)['outcome'], 'PASS')
        self.assertEqual(packages, before)

    def test_future_package_is_not_normalized_to_old_master_season(self):
        c, d = package()
        normalized = checks.normalized_local(c, d)
        self.assertEqual(normalized[0]['season_id'], 'v-league-2027-28')
        self.assertEqual(normalized[0]['id'], 'VL2728-M-001')

    def test_wrong_config_season_or_division_or_competition_id_fails(self):
        for key, wrong in [('season', '2026-27'), ('gender', 'women'),
                           ('competitionId', 'KVL-COMP-VLEAGUE-M-2026-27')]:
            with self.subTest(field=key):
                c, d = package(); c['competition'][key] = wrong
                self.assertIn('COMPETITION_IDENTITY', self.rules(c, d))
                self.assertEqual(checks.competition_links([(c, d)])['outcome'], 'FAIL')
                with self.assertRaises(ValueError):
                    checks.normalized_local(c, d)

    def test_malformed_or_nonconsecutive_season_is_rejected(self):
        for season in ('2027-29', '2027-27', '2027-2028', '2027-8', '2027-28-extra'):
            with self.subTest(season=season):
                c, d = package(season)
                self.assertIn('COMPETITION_IDENTITY', self.rules(c, d))
                with self.assertRaises(ValueError):
                    checks.normalized_local(c, d)

    def test_old_season_or_wrong_division_match_id_cannot_pass(self):
        for mid in ('VL2627-M-001', 'VL2728-W-001', 'VL2728-M-PO-0001'):
            with self.subTest(match_id=mid):
                c, d = package(); d['matches'][0]['id'] = mid
                self.assertIn('MATCH_SEASON_IDENTITY', self.rules(c, d))

    def test_postseason_ids_keep_existing_shape(self):
        for phase in ('QPO', 'PO', 'CH'):
            c, d = package(); d['matches'][0]['id'] = f'VL2728-M-{phase}-001'
            self.assertEqual(checks.matches(c, d, 'candidate')['outcome'], 'PASS')

    def test_cross_season_duplicate_ids_still_fail(self):
        current, future = package('2026-27'), package()
        future[1]['matches'][0]['id'] = current[1]['matches'][0]['id']
        result = checks.competition_links([current, future])
        self.assertIn('CROSS_COMPETITION_MATCH_ID', {f['rule'] for f in result['findings']})

    def test_future_score_rules_remain_strict(self):
        c, d = package()
        d['matches'][0].update(status='final', score={'home': 3, 'away': 0,
            'sets': [{'home': 25, 'away': 20}] * 3})
        self.assertEqual(checks.matches(c, d, 'candidate')['outcome'], 'PASS')
        d['matches'][0]['score']['sets'][2] = {'home': 20, 'away': 25}
        self.assertIn('SET_TOTAL_MISMATCH', self.rules(c, d))
        d['matches'][0]['score']['sets'] = []
        self.assertIn('MISSING_SET_POINTS', self.rules(c, d))

    def test_existing_cup_scope_and_normalization_are_unchanged(self):
        c, d = package()
        c['slug'] = 'kovo-cup-men-2026'
        c['competition'].update(competitionId='KVL-COMP-KOVOCUP-M-2026', season='2026')
        d['matches'][0]['id'] = 'KOVOCUP26-01'
        self.assertEqual(checks.competition_links([(c, d)])['outcome'], 'PASS')
        self.assertEqual(checks.normalized_local(c, d)[0]['season_id'], 'kovo-cup-2026')
        c['competition']['season'] = '2027'
        self.assertEqual(checks.competition_links([(c, d)])['outcome'], 'FAIL')

    def test_existing_main_match_packages_pass(self):
        root = Path(__file__).resolve().parents[1]
        for gender in ('men', 'women'):
            directory = root / 'data' / 'competitions' / f'v-league-{gender}-2026-27'
            c = json.loads((directory / 'config.json').read_text())
            d = json.loads((directory / 'data.json').read_text())
            self.assertEqual(checks.matches(c, d, str(directory))['outcome'], 'PASS')


if __name__ == '__main__':
    unittest.main()
