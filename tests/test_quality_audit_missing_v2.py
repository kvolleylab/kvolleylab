"""Missing evidence is visible but is never counted as an observed result."""
import unittest

from test_quality_audit_v2 import fixture
from scripts.quality_audit.pipeline_v2 import aggregate


class MissingEvidence(unittest.TestCase):
    def test_missing_stage_reports_each_id_without_inflating_observations(self):
        plan, bundles = fixture()
        result = aggregate(plan, bundles[:1], plan['base_sha'])
        self.assertEqual(result['outcome'], 'BLOCKED')
        self.assertEqual(result['execution_status'], 'NOT VERIFIED')
        self.assertEqual(result['observed_count'], 2)
        self.assertEqual(result['reported_count'], 3)
        self.assertEqual(result['missing_ids'], ['third'])
        row = next(c for c in result['checks'] if c['id'] == 'third')
        self.assertEqual(row['outcome'], 'NOT VERIFIED')
        self.assertFalse(row['complete'])
        self.assertEqual(row['timing_scope'], 'aggregation-placeholder')

    def test_partial_stage_and_empty_run_are_blocked_with_complete_inventory(self):
        plan, bundles = fixture()
        bundles[0]['result']['checks'].pop()
        result = aggregate(plan, bundles, plan['base_sha'])
        self.assertIn('CHECK_MISSING_DUPLICATE_OR_UNKNOWN', result['blockers'])
        self.assertEqual(result['missing_ids'], ['second'])
        empty = aggregate(plan, [], plan['base_sha'])
        self.assertEqual(empty['observed_count'], 0)
        self.assertEqual(empty['reported_count'], empty['required_count'])
        self.assertEqual(empty['outcome'], 'BLOCKED')
        self.assertTrue(all(c['outcome'] == 'NOT VERIFIED' for c in empty['checks']))

    def test_complete_run_has_no_placeholder(self):
        plan, bundles = fixture()
        result = aggregate(plan, bundles, plan['base_sha'])
        self.assertEqual(result['outcome'], 'PASS')
        self.assertEqual(result['observed_count'], result['reported_count'])
        self.assertEqual(result['missing_ids'], [])


if __name__ == '__main__':
    unittest.main()
