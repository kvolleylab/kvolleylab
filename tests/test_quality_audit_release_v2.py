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


def passing_artifact(output, stages=None):
    start, end = '2026-11-30T01:00:00+00:00', '2026-11-30T01:00:01+00:00'
    stages = stages or [dict(id='synthetic', kind='synthetic', check_ids=['alpha', 'beta'])]
    plan = dict(version=pipeline.VERSION, commit_sha='a' * 40, tree_sha='b' * 40,
                head_sha='c' * 40, base_sha='d' * 40, implementation_digest='e' * 64,
                manifest_digest=pipeline.digest(stages), run_id='acceptance-450', live=False,
                stages=stages, created_at=start)
    bundles = []
    for stage in stages:
        rows = []
        for name in stage['check_ids']:
            row = check(name, 'PASS', count=1, covered=[name])
            row.update(started_at=start, finished_at=end, duration_seconds=1.0)
            if stage['kind'] == 'node-profile':
                index = stage['profile_shard_index']
                catalog = [f'synthetic-profile-{number}' for number in range(1843)]
                selected = catalog[index::8]
                row['evidence'] = dict(profile_shard_index=index, profile_shard_count=8,
                    profile_total=len(catalog), profile_selected=len(selected),
                    profile_catalog_sha256=pipeline.digest(catalog),
                    profile_selected_ids_sha256=pipeline.digest(selected))
            rows.append(row)
        result = dict(identity=pipeline.identity(plan), stage_id=stage['id'], checks=rows,
                      started_at=start, finished_at=end, duration_seconds=1.0,
                      execution_status='COMPLETE', error_kind=None, telemetry=[], events=[])
        bundles.append({'result': result})
    verified = pipeline.aggregate(plan, bundles, plan['base_sha'])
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

    def test_canonical_manifest_is_present_and_bound_to_independent_digest(self):
        report = self.read('report.json')
        self.assertEqual(report['manifest'], self.plan['stages'])
        self.assertEqual(pipeline.digest(report['manifest']), self.expected['manifest_digest'])
        for mutate in [lambda r: r.pop('manifest'),
                       lambda r: r['manifest'][0]['check_ids'].pop(),
                       lambda r: r['manifest'][0].update(kind='different-kind')]:
            passing_artifact(self.directory)
            self.change_report(mutate)
            self.assertIn('MANIFEST_DIGEST_MISMATCH', self.verify()['blockers'])

    def test_resealed_reduced_or_renamed_check_set_cannot_forge_complete_pass(self):
        def reduce(report):
            report['checks'].pop()
            report['coverage'].update(required_count=1, observed_count=1, nonpass_ids=[])
            report['summary'] = {'PASS': 1}
        for mutate in [reduce, lambda r: r['checks'][1].update(id='a-different-passing-check')]:
            passing_artifact(self.directory)
            self.change_report(mutate)
            self.assertIn('REQUIRED_CHECK_SET_MISMATCH', self.verify()['blockers'])

    def test_resealed_renamed_stage_cannot_replace_required_stage(self):
        self.change_report(lambda r: r['stages'][0].update(stage_id='replacement'))
        self.assertIn('REQUIRED_STAGE_SET_MISMATCH', self.verify()['blockers'])

    def test_all_atomic_and_derived_legacy_ids_remain_mandatory(self):
        stages = [dict(id='python', kind='python', check_ids=['synthetic:python']),
                  dict(id='ui', kind='ui', check_ids=['synthetic:ui'])]
        stages += [dict(id=f'profile-{index}', kind='node-profile', profile_shard_index=index,
                        check_ids=[f'synthetic:profile:{index}']) for index in range(8)]
        self.plan = passing_artifact(self.directory, stages)
        self.expected = pipeline.identity(self.plan)
        # Ten atomic IDs + four required compatibility summaries.
        self.assertEqual(self.verify()['check_count'], 14)
        derived = ['regression:python', 'ui:runner', 'audit:execution',
                   'regression:player-profile-coverage.test.mjs']
        for omitted in ['synthetic:python', 'synthetic:profile:0', *derived]:
            with self.subTest(omitted=omitted):
                passing_artifact(self.directory, stages)
                def remove_required(report):
                    report['checks'] = [row for row in report['checks'] if row['id'] != omitted]
                    report['coverage'].update(required_count=13, observed_count=13, nonpass_ids=[])
                    report['summary'] = {'PASS': 13}
                self.change_report(remove_required)
                self.assertIn('REQUIRED_CHECK_SET_MISMATCH', self.verify()['blockers'])


if __name__ == '__main__':
    unittest.main()
