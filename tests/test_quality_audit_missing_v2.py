"""Missing evidence is visible but is never counted as an observed result."""
from copy import deepcopy
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from test_quality_audit_v2 import artifact, fixture
from scripts.quality_audit import pipeline_v2 as pipeline
from scripts.quality_audit import stages_v2 as stages
from scripts.quality_audit.core import check, finding, reconcile
from scripts.quality_audit.pipeline_v2 import aggregate
from scripts.quality_audit.release_gate_v2 import verify_report_directory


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


class RetainedFindingGate(unittest.TestCase):
    def previous(self, status='CONFIRMED', scope='retired-scope', entity='public-entity'):
        item = finding('PRIOR_FINDING', scope, entity, status=status)
        state, _ = reconcile([check(scope, 'FAIL', findings=[item], covered=[entity])],
                             at='2026-11-29T00:00:00+09:00', commit='0' * 40, run_id='prior')
        state['findings'][item['id']]['processing'] = 'IN_REVIEW'
        state['operations']['retired-access'] = dict(consecutive_failures=2, warned=False, last_run='prior')
        return state

    def test_uncovered_previous_findings_block_all_producer_outputs_and_consumer(self):
        for status in ('CONFIRMED', 'SUSPECTED', 'NOT VERIFIED'):
            with self.subTest(status=status), tempfile.TemporaryDirectory() as directory:
                plan, bundles = fixture()
                verified = aggregate(plan, bundles, plan['base_sha'])
                previous = self.previous(status)
                unchanged = deepcopy(previous)
                report = pipeline.write_report(plan, verified, directory, previous)
                self.assertEqual(verified['outcome'], 'PASS')  # atomic evidence stays unchanged
                self.assertEqual(report['gate'], dict(enforced=True, outcome='BLOCKED',
                                                     blockers=['UNRESOLVED_FINDING']))
                gate = json.loads((Path(directory) / 'release-gate.json').read_text())
                self.assertEqual(gate['outcome'], 'BLOCKED')
                self.assertEqual(gate['blockers'], report['gate']['blockers'])
                self.assertIn('\n## 최종 게이트\n\nBLOCKED\n', (Path(directory) / 'report.md').read_text())
                self.assertEqual(verify_report_directory(directory, pipeline.identity(plan))['outcome'], 'BLOCKED')
                stored = json.loads((Path(directory) / 'state.json').read_text())
                self.assertEqual(stored, previous)  # no resolution, counter reset, or notification history loss
                self.assertEqual(previous, unchanged)
                self.assertEqual(report['events'], [])

    def test_exact_current_coverage_can_resolve_previous_finding_and_pass(self):
        plan, bundles = fixture()
        previous = self.previous(scope='first', entity='first')
        with tempfile.TemporaryDirectory() as directory:
            report = pipeline.write_report(plan, aggregate(plan, bundles, plan['base_sha']), directory, previous)
            self.assertEqual(report['gate']['outcome'], 'PASS')
            self.assertEqual(report['findings'][0]['verification'], 'RESOLVED')
            self.assertEqual(verify_report_directory(directory, pipeline.identity(plan))['outcome'], 'PASS')
            stored = json.loads((Path(directory) / 'state.json').read_text())
            self.assertEqual(stored['operations'], previous['operations'])

    def test_already_resolved_history_remains_resolved_and_allows_pass(self):
        plan, bundles = fixture()
        previous = self.previous()
        for item in previous['findings'].values():
            item.update(verification='RESOLVED', processing='RESOLVED', resolved_at='2026-11-29T01:00:00+09:00')
        with tempfile.TemporaryDirectory() as directory:
            report = pipeline.write_report(plan, aggregate(plan, bundles, plan['base_sha']), directory, previous)
            self.assertEqual(report['gate']['outcome'], 'PASS')
            self.assertEqual(verify_report_directory(directory, pipeline.identity(plan))['outcome'], 'PASS')
            self.assertEqual(json.loads((Path(directory) / 'state.json').read_text()), previous)

    def test_aggregate_cli_returns_failure_when_only_retained_history_blocks(self):
        plan, bundles = fixture()
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            pipeline.atomic_json(directory / 'plan.json', plan)
            pipeline.atomic_json(directory / 'state.json', self.previous())
            for bundle in bundles:
                artifact(directory / 'stages', bundle['result'])
            with patch.object(pipeline, 'validate_plan'), contextlib.redirect_stdout(io.StringIO()) as output:
                code = pipeline.main(['aggregate', '--root', str(Path(__file__).resolve().parents[1]),
                    '--plan', str(directory / 'plan.json'), '--state', str(directory / 'state.json'),
                    '--artifacts', str(directory / 'stages'), '--current-base', plan['base_sha'],
                    '--job-results', '{"plan":"success","checks":"success"}',
                    '--output', str(directory / 'output')])
            self.assertEqual(code, 1)
            self.assertEqual(json.loads(output.getvalue())['gate']['outcome'], 'BLOCKED')
            self.assertEqual(verify_report_directory(directory / 'output', pipeline.identity(plan))['outcome'], 'BLOCKED')


class SafeRegressionEvidence(unittest.TestCase):
    def test_unittest_keeps_only_static_ascii_identifiers(self):
        output = '\n'.join([
            'FAIL: test_resume (test_season.ActivationTests.test_resume) (person="PRIVATE PERSON", token="SECRET")',
            'Traceback (most recent call last): private/file.py',
            'AssertionError: SECRET',
            'ERROR: test_read (package.test_season.ActivationTests.test_read)',
            'FAIL: test_read (package.test_season.ActivationTests.test_other)',
            'FAIL: test_name (package.선수.test_name)',
            'FAIL: PRIVATE PERSON',
        ])
        evidence = stages.failure_identifiers(output, is_node=False)
        self.assertEqual(evidence['failed_test_identifiers'], [
            'test_season.ActivationTests.test_resume',
            'package.test_season.ActivationTests.test_read'])
        self.assertEqual(evidence['failed_test_identifiers_status'], 'CAPTURED')
        self.assertFalse(evidence['failed_test_identifiers_truncated'])
        serialized = json.dumps(evidence)
        for private in ('PRIVATE', 'SECRET', 'private/file.py', 'Traceback', '선수'):
            self.assertNotIn(private, serialized)

    def test_tap_keeps_only_failure_numbers_not_titles_or_diagnostics(self):
        output = '\n'.join(['not ok 12 - PRIVATE PERSON profile', '  error: SECRET',
                            '    not ok 3 - nested PRIVATE PERSON', 'ok 5 - safe',
                            'not ok -1 - invalid', 'not ok 6suffix - invalid'])
        evidence = stages.failure_identifiers(output, is_node=True)
        self.assertEqual(evidence['failed_test_identifiers'], ['tap:12', 'tap:3'])
        self.assertEqual(evidence['failed_test_identifiers_status'], 'CAPTURED')
        self.assertNotIn('PRIVATE', json.dumps(evidence))
        self.assertNotIn('SECRET', json.dumps(evidence))

    def test_limits_and_missing_evidence_are_explicit(self):
        evidence = stages.failure_identifiers('\n'.join(f'not ok {n} - title' for n in range(1, 103)), is_node=True)
        self.assertEqual(evidence['failed_test_identifiers'], [f'tap:{n}' for n in range(1, 101)])
        self.assertTrue(evidence['failed_test_identifiers_truncated'])
        missing = stages.failure_identifiers('not ok 1 - old\n' + 'x' * 262145, is_node=True)
        self.assertEqual(missing['failed_test_identifiers'], [])
        self.assertEqual(missing['failed_test_identifiers_status'], 'NOT CAPTURED')
        self.assertTrue(missing['failed_test_identifiers_truncated'])
        self.assertTrue(stages.failure_identifiers('', is_node=False,
                        tail_truncated=True)['failed_test_identifiers_truncated'])

    def test_regression_and_sanitizer_preserve_safe_ids_without_raw_output(self):
        stage = dict(kind='python', tests=['test_fixture.py'], check_ids=['regression:python:test_fixture.py'])
        output = 'FAIL: test_check (test_fixture.Case.test_check) (private="SECRET")\nRan 1 test\nFAILED (failures=1)'
        run = dict(exit_code=1, timed_out=False, stdout_sha256='a' * 64,
                   tail=output, tail_truncated=True, dependency_error=False)
        rows = []
        with patch.object(stages, 'isolated_checkout', return_value=contextlib.nullcontext(Path('.'))), \
             patch.object(stages, '_bounded_command', return_value=run):
            stages._regression(Path('.'), stage, rows.append)
        result = pipeline.safe_check(rows[0])
        self.assertEqual(result['outcome'], 'FAIL')
        self.assertEqual(result['evidence']['failed_test_identifiers'], ['test_fixture.Case.test_check'])
        self.assertTrue(result['evidence']['failed_test_identifiers_truncated'])
        self.assertNotIn('SECRET', json.dumps(result))
        self.assertNotIn('tail', result['evidence'])

    def test_child_git_maintenance_policy_is_fixed_without_config_file_changes(self):
        with patch.dict(os.environ, {'GIT_CONFIG_COUNT': '1', 'GIT_CONFIG_KEY_0': 'credential.helper',
                                     'GIT_CONFIG_VALUE_0': 'SECRET'}):
            environment = stages._test_env()
        self.assertEqual(environment['GIT_CONFIG_COUNT'], '2')
        self.assertNotIn('SECRET', json.dumps(environment))
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            subprocess.run(['git', 'init', '-q'], cwd=root, env=environment, check=True, capture_output=True)
            before = (root / '.git/config').read_bytes()
            for key, value in (('maintenance.auto', 'false'), ('gc.auto', '0')):
                active = subprocess.run(['git', 'config', '--get', key], cwd=root, env=environment,
                                        check=True, text=True, capture_output=True)
                self.assertEqual(active.stdout.strip(), value)
                local = subprocess.run(['git', 'config', '--local', '--get', key], cwd=root,
                                       env=environment, text=True, capture_output=True)
                self.assertEqual(local.returncode, 1)
            self.assertEqual((root / '.git/config').read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
