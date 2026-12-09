"""Synthetic acceptance for commit/live observation comparison; no live result edits."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from test_quality_audit_fullseason_v2 import FullSeasonFixture
from scripts.quality_audit import checks, sources
from scripts.quality_audit.core import finding, reconcile


class LiveObservationAcceptance(unittest.TestCase):
    checked = '2026-10-31T15:00:00+09:00'
    observed = '2026-10-31T14:55:00+09:00'

    def setUp(self):
        self.fixture = FullSeasonFixture()
        self.raw = self.fixture.men_league['payload']['content'][0]
        self.raw.update(hspoint=1, aspoint=0, hs1point=25, as1point=15, result='W')
        key = '023:001:MALE:1'
        self.config = dict(slug='v-league-men-2026-27', competition=dict(gender='men', season='2026-27',
            competitionId='KVL-COMP-VLEAGUE-M-2026-27'))
        self.match = dict(id=self.fixture.local[0]['id'], date='2026-10-31', time='14:00',
            stage='1라운드', home={'code': 'A'}, away={'code': 'B'}, status='live',
            officialSourceKey=key, source=sources.fullseason_url('001', '023', '201', 'MALE'),
            liveScore=dict(home=1, away=0, sourceKey=key, observedAt=self.observed),
            liveSets=[dict(home=25, away=15, status='completed', observedAt=self.observed)])
        self.data = dict(participants=[dict(code='A', name=self.raw['hsname']),
                                      dict(code='B', name=self.raw['asname'])], matches=[self.match])

    def result(self):
        self.fixture.local[0] = checks.normalized_local(self.config, self.data)[0]
        with patch.object(sources, 'now_kst', return_value=self.checked):
            return sources.fullseason_check(self.fixture.local, fetch=self.fixture)

    def rules(self, result):
        return {f['rule'] for f in result['findings']}

    def test_normalizer_preserves_provisional_scores_without_mutating_published_data(self):
        original = deepcopy(self.data)
        row = checks.normalized_local(self.config, self.data)[0]
        self.assertEqual(row['score'], dict(home=1, away=0, sets=[dict(home=25, away=15)]))
        self.assertEqual(row['live_observation']['observed_at'], self.observed)
        self.assertEqual(self.data, original)
        self.assertNotIn('score', self.match)

    def test_complete_agreeing_live_snapshot_passes_all_276_without_inferred_rally(self):
        self.raw.update(hs2point=10, as2point=9)
        result = self.result()
        self.assertEqual(result['outcome'], 'PASS')
        self.assertTrue(result['complete'])
        self.assertEqual(result['count'], 276)
        self.assertEqual(len(self.fixture.calls), 8)
        self.assertIn(self.match['id'] + ':score', result['covered_entities'])

    def test_actual_incident_shape_is_failure_plus_unverified_not_null_score(self):
        self.raw['hspoint'] = 2
        result = self.result()
        self.assertEqual(result['outcome'], 'FAIL')
        self.assertFalse(result['complete'])
        self.assertEqual(self.rules(result), {'SOURCE_LIVE_WINS', 'SOURCE_LIVE_SET_POINTS_INCOMPLETE'})
        mismatch = next(f for f in result['findings'] if f['rule'] == 'SOURCE_LIVE_WINS')
        self.assertEqual(mismatch['actual'], dict(home=1, away=0))
        self.assertEqual(mismatch['expected'], dict(home=2, away=0))
        self.assertEqual(mismatch['related']['local_observed_at'], self.observed)
        self.assertEqual(mismatch['related']['source_observed_at'], self.checked)
        self.assertEqual(mismatch['related']['observation_times'], 'DIFFERENT')
        incomplete = next(f for f in result['findings'] if f['rule'] == 'SOURCE_LIVE_SET_POINTS_INCOMPLETE')
        self.assertEqual(incomplete['verification'], 'NOT VERIFIED')

    def test_agreeing_counters_with_missing_official_completed_set_never_pass(self):
        self.raw['hspoint'] = 2
        self.match['liveScore']['home'] = 2
        self.match['liveSets'].append(dict(home=25, away=16, status='completed', observedAt=self.observed))
        result = self.result()
        self.assertEqual(result['outcome'], 'NOT VERIFIED')
        self.assertFalse(result['complete'])
        self.assertEqual(self.rules(result), {'SOURCE_LIVE_SET_POINTS_INCOMPLETE'})

    def test_complete_source_with_missing_local_set_is_unverified_not_invented(self):
        self.raw.update(hspoint=2, hs2point=25, as2point=16)
        self.match['liveScore']['home'] = 2
        result = self.result()
        self.assertEqual(result['outcome'], 'NOT VERIFIED')
        self.assertIn('LOCAL_LIVE_SET_POINTS_INCOMPLETE', self.rules(result))

    def test_known_terminal_point_discrepancy_remains_confirmed_failure(self):
        self.match['liveSets'][0]['away'] = 14
        result = self.result()
        self.assertEqual(result['outcome'], 'FAIL')
        self.assertTrue(result['complete'])
        self.assertIn('SOURCE_LIVE_SET_POINTS_1', self.rules(result))

    def test_missing_wrong_or_future_provenance_never_passes_equal_numbers(self):
        changes = [lambda m: m['liveScore'].pop('sourceKey'),
                   lambda m: m['liveScore'].update(sourceKey='023:001:MALE:3'),
                   lambda m: m.update(source='https://example.invalid'),
                   lambda m: m['liveScore'].update(observedAt='2026-10-31T16:00:00+09:00'),
                   lambda m: m['liveScore'].update(observedAt='2026-10-31T14:55:00'),
                   lambda m: m['liveScore'].update(observedAt='untrusted-input')]
        for change in changes:
            with self.subTest(change=changes.index(change)):
                self.setUp()
                change(self.match)
                result = self.result()
                self.assertEqual(result['outcome'], 'NOT VERIFIED')
                self.assertFalse(result['complete'])
                self.assertIn('LOCAL_LIVE_PROVENANCE_UNVERIFIED', self.rules(result))
                self.assertNotIn('untrusted-input', str(result))

    def test_completed_set_requires_its_own_valid_observation_metadata(self):
        for field, value in [('status', 'live'), ('observedAt', '2026-10-31T14:59:00+09:00'),
                             ('observedAt', None)]:
            with self.subTest(field=field, value=value):
                self.setUp()
                self.match['liveSets'][0][field] = value
                result = self.result()
                self.assertEqual(result['outcome'], 'NOT VERIFIED')
                self.assertIn('LOCAL_LIVE_SET_PROVENANCE_UNVERIFIED', self.rules(result))

    def test_malformed_local_wins_points_or_final_score_never_pass(self):
        for change in [lambda m: m['liveScore'].update(home=True),
                       lambda m: m.pop('liveScore'), lambda m: m.pop('liveSets'),
                       lambda m: m.update(liveSets=['untrusted-input']),
                       lambda m: m['liveSets'][0].update(home=25, away=24),
                       lambda m: m.update(score=dict(home=3, away=0, sets=[]))]:
            self.setUp()
            change(self.match)
            result = self.result()
            self.assertEqual(result['outcome'], 'FAIL')
            self.assertNotIn('untrusted-input', str(result))

    def test_official_terminal_next_set_with_lagging_wins_is_unverified(self):
        self.raw.update(hs2point=25, as2point=16)
        result = self.result()
        self.assertEqual(result['outcome'], 'NOT VERIFIED')
        self.assertIn('SOURCE_LIVE_COUNTER_OR_FINALITY_UNVERIFIED', self.rules(result))

    def test_impossible_overshoot_is_not_mistaken_for_an_ongoing_rally(self):
        self.raw.update(hs2point=26, as2point=15)
        result = self.result()
        self.assertEqual(result['outcome'], 'NOT VERIFIED')
        self.assertIn('SOURCE_LIVE_COUNTER_OR_FINALITY_UNVERIFIED', self.rules(result))

    def test_local_scheduled_status_is_failure_without_invented_live_contract_errors(self):
        self.match['status'] = 'scheduled'
        self.match.pop('liveScore')
        self.match.pop('liveSets')
        result = self.result()
        self.assertEqual(result['outcome'], 'FAIL')
        self.assertEqual(self.rules(result), {'SOURCE_STATUS'})

    def test_third_live_win_without_end_marker_is_unverified_even_when_equal(self):
        self.raw.update(hspoint=3, hs2point=25, as2point=16, hs3point=25, as3point=17)
        self.match['liveScore']['home'] = 3
        self.match['liveSets'] += [dict(home=25, away=n, status='completed', observedAt=self.observed)
                                  for n in [16, 17]]
        result = self.result()
        self.assertEqual(result['outcome'], 'NOT VERIFIED')
        self.assertFalse(result['complete'])
        self.assertIn('SOURCE_LIVE_COUNTER_OR_FINALITY_UNVERIFIED', self.rules(result))

    def test_final_score_normalization_and_existing_all_set_comparison_unchanged(self):
        original = dict(home=3, away=0, sets=[dict(home=25, away=15)] * 3)
        self.match.update(status='final', score=original)
        row = checks.normalized_local(self.config, self.data)[0]
        self.assertEqual(row['score'], original)
        self.assertNotIn('live_observation', row)
        self.assertEqual(self.match['score'], original)

    def test_source_digest_includes_live_score_and_incomplete_findings_do_not_resolve_previous(self):
        first = self.result()
        self.raw['hspoint'] = 2
        second = self.result()
        self.assertNotEqual(first['source_digest'], second['source_digest'])
        old = finding('SOURCE_SCORE', 'official:full-season', self.match['id'] + ':score')
        old.update(first_seen=self.observed, last_seen=self.observed)
        state, _ = reconcile([second], dict(findings={old['id']: old}, operations={}), at=self.checked)
        self.assertEqual(state['findings'][old['id']]['verification'], 'CONFIRMED')


if __name__ == '__main__':
    unittest.main()
