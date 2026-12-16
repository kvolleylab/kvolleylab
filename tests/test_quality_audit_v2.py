"""Adversarial acceptance of the complete-evidence release boundary.

These fixtures are synthetic. They do not access production services, change
site data, or count as a completed real-site audit.
"""
from copy import deepcopy
import json
import math
import os
from pathlib import Path
import selectors
import signal
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts.quality_audit import pipeline_v2 as pipeline
from scripts.quality_audit import stages_v2
from scripts.quality_audit.core import check, finding
from scripts.quality_audit.runner import CORE_TESTS
from scripts.quality_audit.issues import add_pipeline_status

ROOT = Path(__file__).resolve().parents[1]
START = '2026-11-30T01:00:00.000+00:00'
END = '2026-11-30T01:00:01.000+00:00'


def fixture():
    stages = [dict(id='one', kind='synthetic', check_ids=['first', 'second']),
              dict(id='two', kind='synthetic', check_ids=['third'])]
    plan = dict(version=pipeline.VERSION, commit_sha='1' * 40, tree_sha='2' * 40,
                head_sha='3' * 40, base_sha='4' * 40, implementation_digest='5' * 64,
                manifest_digest=pipeline.digest(stages), run_id='synthetic-450',
                stages=stages, live=False, created_at=START)
    bundles = []
    for stage in stages:
        rows = []
        for name in stage['check_ids']:
            row = check(name, 'PASS', count=1, covered=[name], note='synthetic fixture')
            row.update(started_at=START, finished_at=END, duration_seconds=1.0)
            rows.append(row)
        bundles.append({'result': dict(identity=pipeline.identity(plan), stage_id=stage['id'],
            checks=rows, started_at=START, finished_at=END, duration_seconds=1.0,
            execution_status='COMPLETE', error_kind=None, telemetry=[], events=[])})
    return plan, bundles


def artifact(directory, result, checkpoint=None):
    folder = Path(directory) / result['stage_id']
    folder.mkdir(parents=True, exist_ok=True)
    if checkpoint is None:
        checkpoint = {**deepcopy(result), 'execution_status': 'RUNNING', 'finished_at': None}
    pipeline.atomic_json(folder / 'result.json', result)
    pipeline.atomic_json(folder / 'checkpoint.json', checkpoint)
    pipeline.atomic_json(folder / 'seal.json', {
        'result_sha256': pipeline.file_digest(folder / 'result.json'),
        'checkpoint_sha256': pipeline.file_digest(folder / 'checkpoint.json')})
    return folder


class ReleaseBoundary(unittest.TestCase):
    def setUp(self):
        self.plan, self.bundles = fixture()

    def aggregate(self, bundles=None, **kwargs):
        return pipeline.aggregate(self.plan, self.bundles if bundles is None else bundles,
                                  kwargs.pop('current_base', self.plan['base_sha']), **kwargs)

    def blocked(self, bundles=None, **kwargs):
        result = self.aggregate(bundles, **kwargs)
        self.assertEqual(result['outcome'], 'BLOCKED')
        self.assertTrue(result['blockers'])
        return result

    def test_complete_matching_evidence_passes(self):
        result = self.aggregate(job_results={'one': 'success', 'two': 'success'})
        self.assertEqual(result['outcome'], 'PASS')
        self.assertEqual(result['execution_status'], 'COMPLETE')
        self.assertEqual(result['required_count'], 3)
        self.assertEqual(result['observed_count'], 3)

    def test_partial_or_missing_stage_cannot_pass(self):
        self.blocked([])
        self.blocked(self.bundles[:1])
        self.bundles[0]['result']['checks'].pop()
        self.blocked()

    def test_runner_cancellation_timeout_and_skipped_job_block(self):
        for outcome in ['cancelled', 'failure', 'timed_out', 'skipped', 'in_progress', None]:
            with self.subTest(outcome=outcome):
                self.blocked(job_results={'one': outcome, 'two': 'success'})

    def test_test_failure_unverified_error_and_not_run_block(self):
        for outcome in ['FAIL', 'NOT VERIFIED', 'ERROR', 'NOT RUN']:
            with self.subTest(outcome=outcome):
                bundles = deepcopy(self.bundles)
                bundles[0]['result']['checks'][0]['outcome'] = outcome
                self.blocked(bundles)

    def test_pass_label_with_incomplete_coverage_blocks(self):
        self.bundles[0]['result']['checks'][0]['complete'] = False
        self.blocked()

    def test_stage_execution_error_even_with_all_passing_checks_blocks(self):
        self.bundles[0]['result']['execution_status'] = 'ERROR'
        self.bundles[0]['result']['error_kind'] = 'Interrupted'
        self.blocked()

    def test_missing_required_check_fields_block(self):
        for field in ['id', 'outcome', 'count', 'complete', 'started_at', 'finished_at', 'duration_seconds']:
            with self.subTest(field=field):
                bundles = deepcopy(self.bundles)
                del bundles[0]['result']['checks'][0][field]
                self.blocked(bundles)

    def test_missing_findings_array_is_not_clean_evidence(self):
        del self.bundles[0]['result']['checks'][0]['findings']
        self.blocked()

    def test_invalid_counts_and_nonfinite_timings_block(self):
        for field, values in [('count', [-1, True, 1.5]),
                              ('duration_seconds', [-1, True, math.nan, math.inf])]:
            for value in values:
                with self.subTest(field=field, value=value):
                    bundles = deepcopy(self.bundles)
                    bundles[0]['result']['checks'][0][field] = value
                    self.blocked(bundles)

    def test_invalid_or_reversed_timestamps_block(self):
        for first, last in [('nonsense', END), (START, 'nonsense'), (END, START)]:
            with self.subTest(first=first, last=last):
                bundles = deepcopy(self.bundles)
                bundles[0]['result']['checks'][0].update(started_at=first, finished_at=last)
                self.blocked(bundles)

    def test_duplicate_unknown_check_or_stage_blocks(self):
        mutations = [
            lambda b: b[0]['result']['checks'].append(deepcopy(b[0]['result']['checks'][0])),
            lambda b: b[0]['result']['checks'][0].update(id='unexpected'),
            lambda b: b.append(deepcopy(b[0])),
            lambda b: b[0]['result'].update(stage_id='unexpected'),
            lambda b: b[1]['result']['checks'][0].update(id='first'),
        ]
        for mutate in mutations:
            bundles = deepcopy(self.bundles)
            mutate(bundles)
            self.blocked(bundles)

    def test_every_identity_component_is_bound(self):
        for field in pipeline.IDENTITY_KEYS:
            with self.subTest(field=field):
                bundles = deepcopy(self.bundles)
                bundles[0]['result']['identity'][field] = 'different'
                self.assertIn('IDENTITY_MISMATCH', self.blocked(bundles)['blockers'])

    def test_changed_or_unavailable_main_blocks(self):
        for current_base in ['f' * 40, None, '']:
            self.blocked(current_base=current_base)

    def test_implementation_version_or_manifest_change_blocks(self):
        for field, value in [('version', '0.0.0'), ('manifest_digest', '0' * 64)]:
            with self.subTest(field=field):
                plan = deepcopy(self.plan)
                plan[field] = value
                result = pipeline.aggregate(plan, self.bundles, plan['base_sha'])
                self.assertEqual(result['outcome'], 'BLOCKED')
        self.plan['stages'][0]['check_ids'].append('new-required-check')
        self.blocked()

    def test_duplicate_manifest_check_ids_are_rejected(self):
        self.plan['stages'][1]['check_ids'] = ['first']
        with self.assertRaises(ValueError):
            self.aggregate()

    def test_forged_pass_with_unresolved_finding_blocks(self):
        for status in ['CONFIRMED', 'SUSPECTED', 'NOT VERIFIED']:
            with self.subTest(status=status):
                bundles = deepcopy(self.bundles)
                bundles[0]['result']['checks'][0]['findings'] = [
                    finding('SYNTHETIC', 'first', 'test', status=status)]
                self.blocked(bundles)

    @staticmethod
    def profile_fixture():
        plan, _ = fixture()
        plan['stages'] = [dict(id=f'profile-{index}', kind='node-profile',
            check_ids=[f'regression:profile:part-{index}']) for index in range(8)]
        plan['manifest_digest'] = pipeline.digest(plan['stages'])
        # Uneven total proves modulo allocation, not merely 8 equal-sized parts.
        catalog = [f'synthetic-player-{index:04}' for index in range(1843)]
        bundles = []
        for index, stage in enumerate(plan['stages']):
            selected = catalog[index::8]
            row = check(stage['check_ids'][0], 'PASS', count=len(selected), covered=[])
            row.update(started_at=START, finished_at=END, duration_seconds=1.0,
                evidence=dict(profile_shard_index=index, profile_shard_count=8,
                    profile_total=len(catalog), profile_selected=len(selected),
                    profile_catalog_sha256=pipeline.digest(catalog),
                    profile_selected_ids_sha256=pipeline.digest(selected)))
            bundles.append({'result': dict(identity=pipeline.identity(plan), stage_id=stage['id'],
                checks=[row], started_at=START, finished_at=END, duration_seconds=1.0,
                execution_status='COMPLETE', error_kind=None, telemetry=[], events=[])})
        return plan, bundles

    def test_eight_profile_partitions_preserve_complete_legacy_scope(self):
        plan, bundles = self.profile_fixture()
        result = pipeline.aggregate(plan, bundles, plan['base_sha'])
        self.assertEqual(result['outcome'], 'PASS')
        self.assertEqual(result['required_count'], 9)
        self.assertEqual(result['observed_count'], 9)
        legacy = next(c for c in result['checks'] if c['id'] == 'regression:player-profile-coverage.test.mjs')
        self.assertEqual(legacy['outcome'], 'PASS')
        self.assertTrue(legacy['complete'])
        self.assertEqual(legacy['count'], 1843)

    def test_profile_partition_coverage_corruption_cannot_pass(self):
        mutations = {
            'different catalog': lambda b: b[0]['result']['checks'][0]['evidence'].update(profile_catalog_sha256='a' * 64),
            'missing partition': lambda b: b.pop(),
            'duplicate index': lambda b: b[1]['result']['checks'][0]['evidence'].update(profile_shard_index=0),
            'false selected count': lambda b: b[0]['result']['checks'][0]['evidence'].update(profile_selected=230),
            'wrong total': lambda b: b[0]['result']['checks'][0]['evidence'].update(profile_total=1842),
            'wrong divisor': lambda b: b[0]['result']['checks'][0]['evidence'].update(profile_shard_count=7),
            'duplicate selection hash': lambda b: b[0]['result']['checks'][0]['evidence'].update(
                profile_selected_ids_sha256=b[1]['result']['checks'][0]['evidence']['profile_selected_ids_sha256']),
            'invalid selection hash': lambda b: b[0]['result']['checks'][0]['evidence'].update(profile_selected_ids_sha256='not-a-sha256'),
            'boolean partition index': lambda b: b[0]['result']['checks'][0]['evidence'].update(profile_shard_index=False),
        }
        for label, mutate in mutations.items():
            with self.subTest(case=label):
                plan, bundles = self.profile_fixture()
                mutate(bundles)
                result = pipeline.aggregate(plan, bundles, plan['base_sha'])
                self.assertEqual(result['outcome'], 'BLOCKED')
                self.assertIn('PROFILE_PARTITION_INCOMPLETE', result['blockers'])

    def test_failed_or_unverified_profile_partition_cannot_be_derived_pass(self):
        for outcome in ['FAIL', 'NOT VERIFIED', 'ERROR']:
            with self.subTest(outcome=outcome):
                plan, bundles = self.profile_fixture()
                bundles[0]['result']['checks'][0]['outcome'] = outcome
                if outcome != 'FAIL':
                    bundles[0]['result']['checks'][0]['complete'] = False
                result = pipeline.aggregate(plan, bundles, plan['base_sha'])
                self.assertEqual(result['outcome'], 'BLOCKED')
                legacy = next(c for c in result['checks'] if c['id'] == 'regression:player-profile-coverage.test.mjs')
                self.assertNotEqual(legacy['outcome'], 'PASS')

    def test_empty_explicit_job_result_and_numeric_identity_boolean_block(self):
        self.blocked(job_results={})
        self.bundles[0]['result']['identity']['live'] = 0
        self.blocked()

    def test_complete_intentional_block_is_not_reported_as_execution_failure(self):
        for execution in ['PASS', 'NOT VERIFIED']:
            with self.subTest(execution=execution):
                report = {'gate': {'outcome': 'BLOCKED'}, 'execution_status': 'COMPLETE',
                          'checks': [check('audit:execution', execution)], 'findings': []}
                add_pipeline_status(report, [], 'failure', run_id='synthetic-blocked')
                operational = [f for f in report['findings'] if f['rule'] == 'OP_EXECUTION']
                self.assertEqual(len(operational), 0 if execution == 'PASS' else 1)


class EvidenceFiles(unittest.TestCase):
    def setUp(self):
        self.plan, self.bundles = fixture()
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)

    def seed(self):
        return [artifact(self.directory, b['result']) for b in self.bundles]

    def assert_blocked(self):
        result = pipeline.aggregate(self.plan, pipeline.load_bundles(self.directory), self.plan['base_sha'])
        self.assertEqual(result['outcome'], 'BLOCKED')

    def test_sealed_evidence_roundtrip(self):
        self.seed()
        result = pipeline.aggregate(self.plan, pipeline.load_bundles(self.directory), self.plan['base_sha'])
        self.assertEqual(result['outcome'], 'PASS')

    def test_missing_or_tampered_result_checkpoint_or_seal_blocks(self):
        for filename in ['result.json', 'checkpoint.json', 'seal.json']:
            for mutation in ['missing', 'tampered', 'malformed']:
                with self.subTest(filename=filename, mutation=mutation):
                    self.seed()
                    target = self.directory / 'one' / filename
                    if mutation == 'missing':
                        target.unlink()
                    else:
                        target.write_text('{}' if mutation == 'tampered' else '{')
                    self.assert_blocked()

    def test_corrupt_checkpoint_cannot_be_resealed_into_valid_evidence(self):
        self.seed()
        artifact(self.directory, self.bundles[0]['result'], {'unexpected': 'schema'})
        self.assert_blocked()

    def test_checkpoint_identity_must_match_final_result(self):
        self.seed()
        checkpoint = deepcopy(self.bundles[0]['result'])
        checkpoint['identity']['commit_sha'] = 'f' * 40
        artifact(self.directory, self.bundles[0]['result'], checkpoint)
        self.assert_blocked()

    def test_symlink_files_cannot_import_external_evidence(self):
        self.seed()
        target = self.directory / 'one/result.json'
        external = self.directory / 'external.json'
        external.write_bytes(target.read_bytes())
        target.unlink()
        target.symlink_to(external)
        self.assert_blocked()

    def test_symlink_stage_directories_are_rejected(self):
        self.seed()
        with tempfile.TemporaryDirectory() as external:
            moved = Path(external) / 'one'
            (self.directory / 'one').rename(moved)
            (self.directory / 'one').symlink_to(moved, target_is_directory=True)
            self.assert_blocked()

    def test_unknown_extra_artifact_does_not_get_ignored(self):
        self.seed()
        (self.directory / 'unrecognized-file').write_text('unexpected')
        self.assert_blocked()


class ReportBoundary(unittest.TestCase):
    def setUp(self):
        self.plan, self.bundles = fixture()
        self.verified = pipeline.aggregate(self.plan, self.bundles, self.plan['base_sha'])

    def test_private_finding_values_and_coverage_are_redacted(self):
        row = check('first', 'FAIL', count=1, covered=['private-player-id'], findings=[
            finding('PRIVATE_FIXTURE', 'first', 'private-player-id', sensitive=True,
                    actual='private-health-note', source_url='https://secret.invalid/token',
                    path='private-master.xlsx')])
        clean = pipeline.safe_check(row)
        text = json.dumps(clean)
        for forbidden in ['private-player-id', 'private-health-note', 'secret.invalid', 'private-master.xlsx']:
            self.assertNotIn(forbidden, text)
        self.assertEqual(clean['covered_entities'], [])

    def test_report_certificate_is_bound_to_all_required_report_files(self):
        with tempfile.TemporaryDirectory() as output:
            pipeline.write_report(self.plan, self.verified, output)
            output = Path(output)
            gate = json.loads((output / 'release-gate.json').read_text())
            seal = json.loads((output / 'report-seal.json').read_text())
            self.assertEqual(gate['outcome'], 'PASS')
            self.assertEqual(gate['identity'], pipeline.identity(self.plan))
            self.assertEqual(gate['report_seal_sha256'], pipeline.file_digest(output / 'report-seal.json'))
            self.assertEqual(set(seal), {'report.json', 'report.md', 'state.json'})
            for name, digest in seal.items():
                self.assertEqual(digest, pipeline.file_digest(output / name))

    def test_first_report_failure_does_not_create_pass_certificate(self):
        with tempfile.TemporaryDirectory() as output:
            with patch.object(Path, 'write_text', side_effect=OSError('synthetic disk failure')):
                with self.assertRaises(OSError):
                    pipeline.write_report(self.plan, self.verified, output)
            self.assertFalse((Path(output) / 'release-gate.json').exists())

    def test_failed_report_replacement_invalidates_old_pass_certificate(self):
        with tempfile.TemporaryDirectory() as output:
            pipeline.write_report(self.plan, self.verified, output)
            self.bundles[0]['result']['checks'][0]['outcome'] = 'FAIL'
            blocked = pipeline.aggregate(self.plan, self.bundles, self.plan['base_sha'])
            with patch.object(Path, 'write_text', side_effect=OSError('synthetic disk failure')):
                with self.assertRaises(OSError):
                    pipeline.write_report(self.plan, blocked, output)
            self.assertFalse((Path(output) / 'release-gate.json').exists(), 'stale PASS certificate survived failed report')


class ResourceTelemetry(unittest.TestCase):
    def test_live_tree_uses_numeric_fields_and_excludes_unrelated_processes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            proc, cgroup = root / 'proc', root / 'cgroup'
            proc.mkdir(); cgroup.mkdir()
            def process(pid, parent, rss, user):
                folder = proc / str(pid); folder.mkdir()
                fields = ['0'] * 22
                fields[0] = 'S'; fields[1] = str(parent)
                fields[11] = str(user); fields[12] = '10'; fields[17] = '2'
                fields[20] = '100000'; fields[21] = str(rss)
                (folder / 'stat').write_text(f'{pid} (PRIVATE_COMMAND (TOKEN)) ' + ' '.join(fields))
                (folder / 'environ').write_text('PRIVATE_SECRET=never-read')
            process(10, 1, 25, 100)
            process(11, 10, 32, 200)
            process(12, 11, 64, 300)
            process(13, 1, 1000, 9000)
            (proc / 'meminfo').write_text('MemTotal: 2048 kB\nMemAvailable: 1024 kB\nMemFree: 512 kB\nSwapTotal: 32 kB\nSwapFree: 16 kB\n')
            for name, value in {'memory.current': '1048576', 'memory.peak': '2097152',
                                'memory.max': 'max', 'pids.current': '4',
                                'memory.events': 'oom 5\noom_kill 2\nPRIVATE_SECRET 100\n',
                                'cpu.stat': 'usage_usec 1234\nnr_throttled 7\n'}.items():
                (cgroup / name).write_text(value)
            row = pipeline.resource_sample(root, proc_root=proc, cgroup_root=cgroup, pid=10)
            self.assertEqual(row['process_count'], 4)
            self.assertEqual(row['live_tree_process_count'], 3)
            self.assertEqual(row['live_descendant_process_count'], 2)
            self.assertEqual(row['live_descendant_rss_bytes'], 96 * os.sysconf('SC_PAGE_SIZE'))
            self.assertEqual(row['live_descendant_cpu_user_seconds'], 500 / os.sysconf('SC_CLK_TCK'))
            self.assertEqual(row['host_memory_available_bytes'], 1024 * 1024)
            self.assertEqual(row['cgroup_memory_event_oom_kill'], 2)
            self.assertEqual(row['cgroup_cpu_usage_usec'], 1234)
            self.assertNotIn('cgroup_memory_limit_bytes', row)
            self.assertTrue(all(type(value) in (int, float) for key, value in row.items() if key != 'at'))
            for forbidden in ['PRIVATE_COMMAND', 'TOKEN', 'PRIVATE_SECRET', 'never-read', 'environ']:
                self.assertNotIn(forbidden, json.dumps(row))

    def test_running_child_rss_is_observed_before_wait_and_no_environment_is_reported(self):
        code = 'import signal,sys; buffer=bytearray(4*1024*1024); print("READY",flush=True); signal.pause()'
        child = subprocess.Popen([sys.executable, '-B', '-c', code], stdout=subprocess.PIPE,
                                 env={**os.environ, 'PRIVATE_TELEMETRY_SENTINEL': 'must-not-appear'}, text=True)
        try:
            self.assertEqual(child.stdout.readline().strip(), 'READY')
            row = pipeline.resource_sample(ROOT)
            self.assertIsNone(child.poll(), 'sample must include an unreaped living child')
            self.assertGreaterEqual(row['live_descendant_process_count'], 1)
            self.assertGreaterEqual(row['live_descendant_rss_bytes'], 4 * 1024 * 1024)
            self.assertNotIn('PRIVATE_TELEMETRY_SENTINEL', json.dumps(row))
            self.assertNotIn('must-not-appear', json.dumps(row))
        finally:
            child.kill(); child.wait(timeout=5)
            child.stdout.close()

    def test_absent_or_disappearing_linux_metrics_do_not_break_stage_execution(self):
        with tempfile.TemporaryDirectory() as temporary:
            proc = Path(temporary) / 'proc'; proc.mkdir()
            (proc / '100').mkdir()  # disappears before its stat can be read
            row = pipeline.resource_sample(temporary, proc_root=proc, cgroup_root=Path(temporary) / 'missing', pid=100)
            self.assertEqual(row['live_tree_process_count'], 0)
            self.assertIn('cpu_user_seconds', row)
            self.assertTrue(all(type(value) in (int, float) for key, value in row.items() if key != 'at'))


class ProcessBoundary(unittest.TestCase):
    def test_sigterm_preserves_completed_check_and_marks_remaining_unverified(self):
        plan, _ = fixture()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / 'protected-checkout'
            output = Path(temporary) / 'evidence'
            root.mkdir()
            marker = root / 'production-source.txt'
            marker.write_text('must remain unchanged')
            code = '''
import json, signal, sys
from pathlib import Path
from scripts.quality_audit import pipeline_v2 as p, stages_v2 as s
from scripts.quality_audit.core import check
p.validate_plan = lambda root, plan: None
def execute(root, stage, emit, base, **kwargs):
    emit(check('first', 'PASS', count=1, covered=['first']))
    print('READY_FOR_TERMINATION', flush=True)
    signal.pause()
s.execute_stage = execute
raise SystemExit(p.run_stage(Path(sys.argv[1]), json.loads(sys.argv[3]), 'one', Path(sys.argv[2])))
'''
            process = subprocess.Popen([sys.executable, '-B', '-c', code, str(root), str(output), json.dumps(plan)],
                cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            self.addCleanup(lambda: process.kill() if process.poll() is None else None)
            # Read individual bytes to avoid text-buffer/select interactions.
            received = bytearray()
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout, selectors.EVENT_READ)
                # Wait for an actual five-second log heartbeat before killing.
                # Logs must carry the numeric sample even if final upload cannot run.
                heartbeats = []
                while not heartbeats:
                    ready = selector.select(timeout=8)
                    self.assertTrue(ready, 'stage did not produce its first checkpoint')
                    data = os.read(process.stdout.fileno(), 4096)
                    self.assertTrue(data, 'stage exited before checkpoint')
                    received.extend(data)
                    heartbeats = [json.loads(line) for line in received.decode().split('\n')[:-1]
                                  if '"event": "heartbeat"' in line]
            self.assertIn(b'READY_FOR_TERMINATION\n', received)
            self.assertEqual(heartbeats[0]['completed'], 1)
            self.assertGreaterEqual(heartbeats[0]['resources']['live_tree_process_count'], 1)
            self.assertTrue(all(type(value) in (int, float) for key, value in heartbeats[0]['resources'].items() if key != 'at'))
            checkpoint = json.loads((output / 'checkpoint.json').read_text())
            self.assertEqual(checkpoint['checks'][0]['id'], 'first')
            process.send_signal(signal.SIGTERM)
            stdout, stderr = process.communicate(timeout=10)
            self.assertEqual(process.returncode, 2, stderr)
            result = json.loads((output / 'result.json').read_text())
            outcomes = {row['id']: row['outcome'] for row in result['checks']}
            self.assertEqual(outcomes, {'first': 'PASS', 'second': 'NOT VERIFIED'})
            self.assertEqual(result['execution_status'], 'ERROR')
            self.assertEqual(result['error_kind'], 'Interrupted')
            self.assertEqual(marker.read_text(), 'must remain unchanged')
            self.assertEqual(sorted(p.name for p in root.iterdir()), ['production-source.txt'])
            self.assertEqual(pipeline.aggregate(plan, [{'result': result}], plan['base_sha'])['outcome'], 'BLOCKED')

    def test_timeout_kills_child_and_cannot_be_a_success(self):
        with tempfile.TemporaryDirectory() as root:
            result = stages_v2._bounded_command([sys.executable, '-B', '-c', 'import time; time.sleep(10)'], Path(root), .05)
        self.assertTrue(result['timed_out'])
        self.assertNotEqual(result['exit_code'], 0)


class CoveragePreservation(unittest.TestCase):
    def test_manifest_keeps_26_node_72_ui_and_every_python_test_file(self):
        stages = stages_v2.manifest(ROOT)
        pipeline.validate_manifest(stages)
        node = sorted({name for stage in stages if stage['kind'] in {'node', 'node-profile', 'node-browser'} for name in stage['tests']})
        profiles = [stage for stage in stages if stage['kind'] == 'node-profile']
        self.assertEqual([s['profile_shard_index'] for s in profiles], list(range(8)))
        self.assertTrue(all(s['profile_shard_count'] == 8 for s in profiles))
        security = next(stage for stage in stages if stage['id'] == 'security')
        self.assertCountEqual(security['check_ids'], ['security:json', 'security:legacy-classification', 'security:retirement'])
        self.assertEqual(len(CORE_TESTS), 27)
        inha = 'inha-domestic-profiles.test.cjs'
        self.assertIn(inha, CORE_TESTS)
        owners = [s for s in stages if inha in s.get('tests', [])]
        self.assertEqual(len(owners), 1)
        self.assertEqual(owners[0]['kind'], 'node')
        self.assertIn('regression:' + inha, owners[0]['check_ids'])
        self.assertCountEqual(node, CORE_TESTS + ['draft-audit-isolated-v2.test.mjs', 'player-source-corrections-v2.test.cjs',
            'player-dob-recovery.test.cjs', 'player-national-pro-identity-collision.test.mjs',
            'vleague-roster-profile-integration.test.cjs', 'player-dob-recovery-browser-v1.cjs'])
        integration = next(stage for stage in stages if stage['id'] == 'node-integration')
        self.assertEqual(integration['tests'], ['player-integration.test.mjs'])
        python = [name for stage in stages if stage['kind'] == 'python' for name in stage['tests']]
        self.assertCountEqual(python, [p.name for p in (ROOT / 'tests').glob('test_*.py')])
        ui = [cid for stage in stages if stage['kind'] == 'ui' for cid in stage['check_ids']]
        expected = [f'ui:{slug}:{view}:{width}' for width in [1180, 390, 360]
            for slug in ['kovo-cup-men-2026', 'kovo-cup-women-2026', 'v-league-men-2026-27', 'v-league-women-2026-27']
            for view in ['overview', 'schedule', 'groups', 'knockout', 'rosters', 'resources']]
        self.assertEqual(ui, expected)
        self.assertEqual(len(set(ui)), 72)
        ui_stages = [stage for stage in stages if stage['kind'] == 'ui']
        self.assertEqual(len(ui_stages), 3)
        self.assertEqual([stage['count'] for stage in ui_stages], [24, 24, 24])

    def test_esm_audit_helper_changes_implementation_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ['scripts/quality_audit/requirements.txt', '.github/workflows/kvl-quality-audit-v1.yml']:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('synthetic fixture')
            before = pipeline.implementation_digest(root)
            helper = root / 'scripts/quality_audit/readonly.mjs'
            helper.write_text('export const version = 1;')
            added = pipeline.implementation_digest(root)
            helper.write_text('export const version = 2;')
            self.assertNotEqual(before, added)
            self.assertNotEqual(added, pipeline.implementation_digest(root))


    def test_retirement_config_changes_identity_and_triggers_own_workflow(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ['scripts/quality_audit/requirements.txt', '.github/workflows/kvl-quality-audit-v1.yml']:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('synthetic fixture')
            before = pipeline.implementation_digest(root)
            config = root / 'config/quality-audit/retired-inputs-v1.json'
            config.parent.mkdir(parents=True)
            config.write_text('{"status":"PROPOSED"}')
            added = pipeline.implementation_digest(root)
            config.write_text('{"status":"APPLIED"}')
            self.assertNotEqual(before, added)
            self.assertNotEqual(added, pipeline.implementation_digest(root))
        import yaml
        workflow = yaml.safe_load((ROOT / '.github/workflows/kvl-quality-audit-v1.yml').read_text())
        events = workflow.get('on', workflow.get(True))
        for event in ['push', 'pull_request']:
            self.assertIn('config/quality-audit/**', events[event]['paths'])


if __name__ == '__main__':
    unittest.main()
