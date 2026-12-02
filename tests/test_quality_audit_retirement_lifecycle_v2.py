"""A committed retirement may close exactly one historical parse finding."""
from copy import deepcopy
from hashlib import sha256
import unittest

from scripts.quality_audit.core import check, finding, reconcile, _verified_placeholder_retirement
from scripts.quality_audit.pipeline_v2 import safe_check


ORIGINAL = 'data/master/vnl-2026-men-matches-v2.json'
CONTRACT_ID = 'KVL-VNL-2026-MEN-PLACEHOLDER-V1'
TIME = '2026-12-02T12:00:00+09:00'
LATER = '2026-12-02T12:01:00+09:00'


class RetirementLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.old = finding('JSON_PARSE', 'security:json', ORIGINAL, path=ORIGINAL)
        self.previous, _ = reconcile(
            [check('security:json', 'FAIL', findings=[self.old], count=1,
                   covered=[ORIGINAL])], at=TIME, commit='old', run_id='before')

    def evidence(self):
        retirement = check('security:retirement', 'PASS', count=1, covered=[ORIGINAL])
        retirement.update(retirement_verified_from_head=True,
                          retirement_contract_id=CONTRACT_ID,
                          retirement_manifest_sha256=sha256(b'committed manifest fixture').hexdigest())
        return [retirement, check('security:json', 'PASS', count=2,
                                 covered=['data/current-a.json', 'data/current-b.json'])]

    def reconcile(self, checks=None, previous=None, run='after'):
        return reconcile(self.evidence() if checks is None else checks,
                         self.previous if previous is None else previous,
                         at=LATER, commit='retirement', run_id=run)

    def assert_unresolved(self, checks, previous=None):
        state, _ = self.reconcile(checks, previous)
        self.assertEqual(state['findings'][self.old['id']]['verification'], 'CONFIRMED')
        self.assertIsNone(state['findings'][self.old['id']]['resolved_at'])

    def test_fixed_identity_matches_historical_finding(self):
        self.assertEqual(self.old['id'], 'KVL-QA-CF9992DBB4ABFE4F')
        self.assertEqual(sha256(ORIGINAL.encode()).hexdigest(),
                         '810b3d77c474b4c4d4f8e24e4cd41af7f0e6c9b83fb60a3cdf5a213e83a16e92')

    def test_complete_committed_retirement_resolves_exact_old_parse(self):
        before = deepcopy(self.previous)
        state, events = self.reconcile()
        old = state['findings'][self.old['id']]
        self.assertEqual(old['verification'], 'RESOLVED')
        self.assertEqual(old['processing'], 'RESOLVED')
        self.assertEqual(old['resolved_at'], LATER)
        self.assertEqual(old['first_seen'], TIME)
        self.assertEqual(old['github_sha'], 'retirement')
        self.assertEqual(old['last_run'], 'after')
        self.assertEqual(old['occurrences'], 1)
        self.assertEqual(events, [])
        self.assertEqual(self.previous, before)

    def test_repeat_resolution_is_idempotent(self):
        state, _ = self.reconcile()
        again, events = self.reconcile(previous=state)
        self.assertEqual(state, again)
        self.assertEqual(events, [])

    def test_missing_retirement_cannot_turn_deletion_into_coverage(self):
        self.assert_unresolved(self.evidence()[1:])

    def test_standalone_adapter_without_committed_proof_cannot_resolve(self):
        checks = self.evidence()
        for key in ('retirement_verified_from_head', 'retirement_contract_id',
                    'retirement_manifest_sha256'):
            checks[0].pop(key)
        self.assert_unresolved(checks)

    def test_each_proof_field_is_required(self):
        for key in ('retirement_verified_from_head', 'retirement_contract_id',
                    'retirement_manifest_sha256', 'count'):
            with self.subTest(missing=key):
                checks = self.evidence()
                checks[0].pop(key)
                self.assert_unresolved(checks)

    def test_wrong_proof_values_cannot_resolve(self):
        for key, values in (
            ('retirement_verified_from_head', [False, 1, 'true', None]),
            ('retirement_contract_id', ['wrong', '', None]),
            ('retirement_manifest_sha256', ['a' * 63, 'g' * 64, 'A' * 64, '', None, 0]),
            ('count', [0, 2, True, '1', 1.0]),
            ('findings', [[finding('OTHER', 'security:retirement', 'fixture')]]),
            ('covered_entities', [[], [ORIGINAL, ORIGINAL], ['data/other.json'], ORIGINAL]),
        ):
            for value in values:
                with self.subTest(key=key, value=value):
                    checks = self.evidence()
                    checks[0][key] = value
                    self.assert_unresolved(checks)

    def test_guard_rejects_malformed_generic_check_schema(self):
        # Reconciliation consumes schema-valid checks. The guard also refuses
        # malformed inputs before they could provide exceptional coverage.
        for key in ('findings', 'covered_entities'):
            checks = self.evidence()
            checks[0].pop(key)
            self.assertIsNone(_verified_placeholder_retirement(checks))
        for key, value in [('findings', None), ('covered_entities', [None])]:
            checks = self.evidence()
            checks[0][key] = value
            self.assertIsNone(_verified_placeholder_retirement(checks))

    def test_duplicate_retirement_checks_cannot_resolve(self):
        checks = self.evidence()
        checks.append(deepcopy(checks[0]))
        self.assert_unresolved(checks)

    def test_missing_or_duplicate_current_json_scan_cannot_resolve(self):
        self.assert_unresolved(self.evidence()[:1])
        checks = self.evidence()
        checks.append(deepcopy(checks[1]))
        self.assert_unresolved(checks)

    def test_partial_or_unverified_json_scan_cannot_resolve(self):
        for outcome, complete in [('PASS', False), ('FAIL', False), ('NOT VERIFIED', True),
                                  ('NOT RUN', True), ('PASS', 1)]:
            with self.subTest(outcome=outcome, complete=complete):
                checks = self.evidence()
                checks[1].update(outcome=outcome, complete=complete)
                self.assert_unresolved(checks)

    def test_failed_or_incomplete_retirement_cannot_resolve(self):
        for outcome, complete in [('FAIL', True), ('NOT VERIFIED', True), ('NOT RUN', True),
                                  ('PASS', False), ('PASS', 1)]:
            with self.subTest(outcome=outcome, complete=complete):
                checks = self.evidence()
                checks[0].update(outcome=outcome, complete=complete)
                self.assert_unresolved(checks)

    def test_other_current_json_failure_is_retained(self):
        checks = self.evidence()
        other = finding('JSON_PARSE', 'security:json', 'data/current-a.json', path='data/current-a.json')
        checks[1] = check('security:json', 'FAIL', findings=[other], count=2,
                          covered=['data/current-a.json', 'data/current-b.json'])
        state, events = self.reconcile(checks)
        self.assertEqual(state['findings'][self.old['id']]['verification'], 'RESOLVED')
        self.assertEqual(state['findings'][other['id']]['verification'], 'CONFIRMED')
        self.assertEqual(events, [{'id': other['id'], 'event': 'NEW_CONFIRMED', 'public': True}])

    def test_other_deleted_paths_rules_and_private_findings_stay_unresolved(self):
        unrelated = [
            finding('JSON_PARSE', 'security:json', 'data/other.json', path='data/other.json'),
            finding('NONPUBLIC_DATA', 'security:json', ORIGINAL, path=ORIGINAL),
            finding('JSON_PARSE', 'other-scope', ORIGINAL, path=ORIGINAL),
            finding('PRIVATE_DATA', 'private', 'private-fixture', sensitive=True),
        ]
        previous, _ = reconcile([check('security:json', 'FAIL', findings=[self.old, *unrelated])],
                                at=TIME, commit='old', run_id='before')
        state, _ = self.reconcile(previous=previous)
        self.assertEqual(state['findings'][self.old['id']]['verification'], 'RESOLVED')
        for item in unrelated:
            self.assertEqual(state['findings'][item['id']]['verification'], 'CONFIRMED')

    def test_old_record_must_match_every_pinned_identity_field(self):
        for key, value in [('id', 'wrong'), ('rule', 'OTHER'), ('check_id', 'other'),
                           ('entity', 'data/other.json'), ('path', 'data/other.json')]:
            with self.subTest(key=key):
                previous = deepcopy(self.previous)
                previous['findings'][self.old['id']][key] = value
                self.assert_unresolved(self.evidence(), previous)

    def test_wrong_registry_key_cannot_resolve(self):
        previous = deepcopy(self.previous)
        previous['findings']['wrong'] = previous['findings'].pop(self.old['id'])
        state, _ = self.reconcile(previous=previous)
        self.assertEqual(state['findings']['wrong']['verification'], 'CONFIRMED')

    def test_current_reappearance_overrides_retirement_claim(self):
        checks = self.evidence()
        checks[1] = check('security:json', 'FAIL', findings=[self.old], count=1,
                          covered=[ORIGINAL])
        self.assert_unresolved(checks)

    def test_resolved_parse_reopens_on_current_reappearance(self):
        resolved, _ = self.reconcile()
        checks = self.evidence()
        checks[1] = check('security:json', 'FAIL', findings=[self.old], count=1,
                          covered=[ORIGINAL])
        state, events = self.reconcile(checks, previous=resolved, run='reappeared')
        self.assertEqual(state['findings'][self.old['id']]['verification'], 'CONFIRMED')
        self.assertEqual(events, [{'id': self.old['id'], 'event': 'REOPENED', 'public': True}])

    def test_sanitized_checkpoint_preserves_required_public_proof(self):
        checks = [safe_check(item) for item in self.evidence()]
        state, _ = self.reconcile(checks)
        self.assertEqual(state['findings'][self.old['id']]['verification'], 'RESOLVED')


if __name__ == '__main__':
    unittest.main()
