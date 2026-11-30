"""The artifact consumer rejects incomplete, inconsistent and stale release evidence."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import tempfile
import unittest

from scripts.quality_audit import pipeline_v2 as pipeline
from scripts.quality_audit import release_gate_v2 as release
from scripts.quality_audit.core import check, finding


def passing_artifact(output):
    start, end = '2026-11-30T01:00:00+00:00', '2026-11-30T01:00:01+00:00'
    stages = [dict(id='synthetic', kind='synthetic', check_ids=['alpha', 'beta'])]
    plan = dict(version=pipeline.VERSION, commit_sha='a' * 40, tree_sha='b' * 40,
                head_sha='c' * 40, base_sha='d' * 40, implementation_digest='e' * 64,
                manifest_digest=pipeline.digest(stages), run_id='acceptance-450', live=False,
                stages=stages, created_at=start)
    rows = []
    for name in ['alpha', 'beta']:
        row = check(name, 'PASS', count=1, covered=[name])
        row.update(started_at=start, finished_at=end, duration_seconds=1.0)
        rows.append(row)
    result = dict(identity=pipeline.identity(plan), stage_id='synthetic', checks=rows,
                  started_at=start, finished_at=end, duration_seconds=1.0,
                  execution_status='COMPLETE', error_kind=None, telemetry=[], events=[])
    verified = pipeline.aggregate(plan, [{'result': result}], plan['base_sha'])
    assert verified['outcome'] == 'PASS'
    pipeline.write_report(plan, verified, output)
    return plan


class Consumer(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)
        self.plan = passing_artifact(self.directory)
        self.expected = pipeline.identity(self.plan)

    def verify(self, expected=None):
        return release.verify_report_directory(self.directory, self.expected if expected is None else expected)

    def blocked(self):
        result = self.verify()
        self.assertEqual(result['outcome'], 'BLOCKED')
        self.assertTrue(result['blockers'])

    def read(self, name):
        return json.loads((self.directory / name).read_text())

    def rewrite(self, name, value):
        pipeline.atomic_json(self.directory / name, value)

    def reseal(self):
        self.rewrite('report-seal.json', {name: pipeline.file_digest(self.directory / name)
                                        for name in release.REQUIRED_FILES})
        gate = self.read('release-gate.json')
        gate['report_seal_sha256'] = pipeline.file_digest(self.directory / 'report-seal.json')
        self.rewrite('release-gate.json', gate)

    def change_report(self, mutate):
        report = self.read('report.json')
        mutate(report)
        self.rewrite('report.json', report)
        self.reseal()

    def test_complete_sealed_report_passes_and_cli_exits_zero(self):
        self.assertEqual(self.verify(), {'outcome': 'PASS', 'check_count': 2, 'blockers': []})
        args = ['--report-dir', str(self.directory)]
        for argument, field in [('commit', 'commit_sha'), ('tree', 'tree_sha'), ('head', 'head_sha'),
                                ('base', 'base_sha'), ('implementation-digest', 'implementation_digest'),
                                ('manifest-digest', 'manifest_digest'), ('run-id', 'run_id')]:
            args.extend(['--' + argument, self.expected[field]])
        stream = io.StringIO()
        with redirect_stdout(stream):
            status = release.main(args)
        self.assertEqual(status, 0)
        self.assertEqual(json.loads(stream.getvalue())['outcome'], 'PASS')

    def test_every_required_file_missing_or_corrupted_blocks(self):
        for name in (*release.REQUIRED_FILES, 'report-seal.json', 'release-gate.json'):
            for mode in ['missing', 'malformed', 'empty']:
                with self.subTest(name=name, mode=mode):
                    passing_artifact(self.directory)
                    target = self.directory / name
                    if mode == 'missing':
                        target.unlink()
                    else:
                        target.write_text('{' if mode == 'malformed' else '')
                    self.blocked()

    def test_tampered_markdown_and_state_are_not_ignored(self):
        for name in ['report.md', 'state.json']:
            with self.subTest(name=name):
                passing_artifact(self.directory)
                with (self.directory / name).open('a') as handle:
                    handle.write('tampered')
                self.blocked()

    def test_all_expected_identity_fields_are_independently_bound(self):
        for field in pipeline.IDENTITY_KEYS:
            with self.subTest(field=field):
                expected = deepcopy(self.expected)
                if field == 'live':
                    expected[field] = True
                elif field == 'run_id':
                    expected[field] = 'new-run'
                elif field == 'version':
                    expected[field] = '3.0.0'
                else:
                    expected[field] = '0' * len(expected[field])
                self.assertEqual(self.verify(expected)['outcome'], 'BLOCKED')

    def test_stale_base_blocks_even_with_all_pass_labels(self):
        newer = {**self.expected, 'base_sha': 'f' * 40}
        self.assertEqual(self.verify(newer)['outcome'], 'BLOCKED')

    def test_report_and_certificate_identity_must_both_match(self):
        for filename in ['report.json', 'release-gate.json']:
            for field in pipeline.IDENTITY_KEYS:
                with self.subTest(filename=filename, field=field):
                    passing_artifact(self.directory)
                    document = self.read(filename)
                    document['identity'][field] = 'mixed-identity'
                    self.rewrite(filename, document)
                    if filename == 'report.json':
                        self.reseal()
                    self.blocked()

    def test_live_boolean_cannot_be_replaced_with_integer(self):
        gate = self.read('release-gate.json')
        gate['identity']['live'] = 0
        self.rewrite('release-gate.json', gate)
        self.blocked()

    def test_blocked_certificate_or_report_cannot_authorize_release(self):
        for filename in ['release-gate.json', 'report.json']:
            with self.subTest(filename=filename):
                passing_artifact(self.directory)
                document = self.read(filename)
                gate = document if filename == 'release-gate.json' else document['gate']
                gate['outcome'] = 'BLOCKED'
                gate['blockers'] = ['REQUIRED_CHECK_NOT_PASS']
                self.rewrite(filename, document)
                if filename == 'report.json':
                    self.reseal()
                self.blocked()

    def test_forged_pass_summary_cannot_hide_failed_or_incomplete_checks(self):
        for mutation in [lambda r: r['checks'][0].update(outcome='FAIL'),
                         lambda r: r['checks'][0].update(complete=False),
                         lambda r: r['checks'][0].update(outcome='NOT VERIFIED'),
                         lambda r: r['checks'][0].update(outcome='ERROR'),
                         lambda r: r.update(execution_status='NOT VERIFIED')]:
            passing_artifact(self.directory)
            self.change_report(mutation)
            self.blocked()

    def test_forged_coverage_counts_empty_or_duplicate_checks_block(self):
        mutations = [lambda r: r['coverage'].update(required_count=3),
                     lambda r: r['coverage'].update(observed_count=1),
                     lambda r: r['coverage'].update(nonpass_ids=['alpha']),
                     lambda r: r['checks'].pop(),
                     lambda r: r['checks'].clear(),
                     lambda r: r['checks'][1].update(id='alpha'),
                     lambda r: r.update(summary={'PASS': 3}),
                     lambda r: r['coverage'].update(required_count=True)]
        for mutate in mutations:
            passing_artifact(self.directory)
            self.change_report(mutate)
            self.blocked()

    def test_missing_check_timing_or_stage_evidence_blocks(self):
        mutations = [lambda r: r['checks'][0].pop('started_at'),
                     lambda r: r['stages'].clear(),
                     lambda r: r['stages'][0].update(execution_status='ERROR'),
                     lambda r: r['stages'][0].update(error_kind='Interrupted'),
                     lambda r: r['stages'][0].pop('duration_seconds')]
        for mutate in mutations:
            passing_artifact(self.directory)
            self.change_report(mutate)
            self.blocked()

    def test_resealed_unresolved_finding_or_conflicting_state_blocks(self):
        item = finding('SYNTHETIC', 'alpha', 'synthetic-failure')
        report = self.read('report.json')
        report['findings'] = [item]
        self.rewrite('report.json', report)
        state = self.read('state.json')
        state['findings'] = {item['id']: item}
        self.rewrite('state.json', state)
        self.reseal()
        self.blocked()
        # Even a RESOLVED report must agree with the sealed state artifact.
        report['findings'][0]['verification'] = 'RESOLVED'
        self.rewrite('report.json', report)
        self.reseal()
        self.blocked()

    def test_resealed_malformed_state_is_not_valid_evidence(self):
        (self.directory / 'state.json').write_text('{not json')
        self.reseal()
        self.blocked()

    def test_seal_must_list_exact_required_files(self):
        seal = self.read('report-seal.json')
        del seal['state.json']
        self.rewrite('report-seal.json', seal)
        gate = self.read('release-gate.json')
        gate['report_seal_sha256'] = pipeline.file_digest(self.directory / 'report-seal.json')
        self.rewrite('release-gate.json', gate)
        self.blocked()

    def test_symlink_artifacts_and_report_directory_block(self):
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / 'report.json'
            target.write_bytes((self.directory / 'report.json').read_bytes())
            (self.directory / 'report.json').unlink()
            (self.directory / 'report.json').symlink_to(target)
            self.blocked()
            linked = Path(temporary) / 'reports'
            linked.symlink_to(self.directory, target_is_directory=True)
            self.assertEqual(release.verify_report_directory(linked, self.expected)['outcome'], 'BLOCKED')

    def test_rejection_output_contains_no_artifact_text_or_paths(self):
        (self.directory / 'release-gate.json').write_text('private-token-do-not-display')
        result = self.verify()
        self.assertEqual(result['outcome'], 'BLOCKED')
        public = json.dumps(result)
        self.assertNotIn('private-token-do-not-display', public)
        self.assertNotIn(str(self.directory), public)


if __name__ == '__main__':
    unittest.main()
