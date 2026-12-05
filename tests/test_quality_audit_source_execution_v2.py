"""Credential boundary and full-manifest acceptance; no real credentials or writes."""
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import yaml

from scripts.quality_audit import source_execution_v2 as source
from scripts.quality_audit.pipeline_v2 import aggregate, digest
from scripts.quality_audit.stages_v2 import manifest

ROOT = Path(__file__).resolve().parents[1]
SHA, BASE, MERGE, TREE = ('a' * 40, 'b' * 40, 'c' * 40, 'd' * 40)


def environment():
    return dict(KVL_PRIVATE_SOURCES='true', GITHUB_EVENT_NAME='workflow_dispatch',
                GITHUB_REPOSITORY=source.REPOSITORY, GITHUB_ACTOR=source.OWNER,
                GITHUB_TRIGGERING_ACTOR=source.OWNER, KVL_REVIEWED_SHA=SHA,
                KVL_APPROVED_SHA=SHA, GITHUB_SHA=SHA, GITHUB_WORKFLOW_SHA=SHA,
                GITHUB_REF='refs/heads/reviewed', KVL_AUDIT_PR='455', KVL_LIVE='true',
                GITHUB_WORKFLOW_REF=source.REPOSITORY + '/.github/workflows/kvl-quality-audit-v1.yml@refs/heads/reviewed')


class SourceExecution(unittest.TestCase):
    def test_owner_reviewed_manual_run_only(self):
        good = environment()
        self.assertEqual(source.authority(good), SHA)
        changes = {'KVL_PRIVATE_SOURCES': ['false', 'TRUE', ''],
                   'GITHUB_EVENT_NAME': ['pull_request', 'push', 'schedule', 'pull_request_target'],
                   'GITHUB_REPOSITORY': ['attacker/fork'], 'GITHUB_ACTOR': ['other'],
                   'GITHUB_TRIGGERING_ACTOR': ['other'], 'KVL_REVIEWED_SHA': ['', '$(echo X)', 'f' * 40],
                   'KVL_APPROVED_SHA': ['', 'f' * 40], 'GITHUB_SHA': ['f' * 40],
                   'GITHUB_WORKFLOW_SHA': ['f' * 40], 'GITHUB_REF': ['refs/tags/reviewed'],
                   'GITHUB_WORKFLOW_REF': ['other/workflow@refs/heads/reviewed'],
                   'KVL_AUDIT_PR': ['0', '-1', '455/../../main', '455\n456'], 'KVL_LIVE': ['false']}
        for key, values in changes.items():
            for value in values:
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    source.authority(dict(good, **{key: value}))

    def test_preflight_blocks_drift_dirty_tree_and_non_merge_targets(self):
        replies = {('status', '--porcelain', '--untracked-files=normal'): '',
                   ('rev-parse', 'HEAD'): MERGE, ('show', '-s', '--format=%P', 'HEAD'): BASE + ' ' + SHA,
                   ('rev-parse', 'HEAD^{tree}'): TREE, ('rev-parse', SHA + '^{tree}'): TREE,
                   ('ls-remote', 'origin', 'refs/heads/main'): BASE + '\trefs/heads/main',
                   ('ls-remote', 'origin', 'refs/pull/455/merge'): MERGE + '\trefs/pull/455/merge'}
        def read(_root, *args):
            return replies[args]
        with patch.object(source, 'git', side_effect=read):
            self.assertEqual(source.preflight(ROOT, environment()), dict(head_sha=SHA, commit_sha=MERGE, base_sha=BASE))
            cases = [(('status', '--porcelain', '--untracked-files=normal'), ' M scripts/x.py'),
                     (('show', '-s', '--format=%P', 'HEAD'), BASE),
                     (('show', '-s', '--format=%P', 'HEAD'), SHA + ' ' + BASE),
                     (('rev-parse', SHA + '^{tree}'), 'e' * 40),
                     (('ls-remote', 'origin', 'refs/heads/main'), 'e' * 40 + '\trefs/heads/main'),
                     (('ls-remote', 'origin', 'refs/pull/455/merge'), 'e' * 40 + '\trefs/pull/455/merge')]
            for key, value in cases:
                old = replies[key]
                replies[key] = value
                with self.subTest(key=key), self.assertRaises(ValueError):
                    source.preflight(ROOT, environment())
                replies[key] = old

    def test_partition_preserves_every_existing_check_exactly_once(self):
        plan = dict(stages=manifest(ROOT))
        expected = {s['id']: s for s in plan['stages']}
        for enabled in (False, True):
            public, private = source.matrices(plan, enabled)
            ids = [s['stage'] for s in public['include'] + (private['include'] if enabled else [])]
            self.assertEqual(len(ids), len(set(ids)))
            self.assertEqual(set(ids), set(expected))
            checks = [cid for sid in ids for cid in expected[sid]['check_ids']]
            self.assertEqual(len(checks), len(set(checks)))
            self.assertEqual(set(checks), {cid for s in plan['stages'] for cid in s['check_ids']})
            self.assertEqual({s['stage'] for s in private['include']}, {'drive', 'limitations'})
        for mutation in ('duplicate-stage', 'duplicate-check', 'missing-private', 'wrong-kind'):
            bad = deepcopy(plan)
            if mutation == 'duplicate-stage': bad['stages'].append(deepcopy(bad['stages'][0]))
            if mutation == 'duplicate-check': bad['stages'][0]['check_ids'].append(bad['stages'][1]['check_ids'][0])
            if mutation == 'missing-private': bad['stages'] = [s for s in bad['stages'] if s['id'] != 'drive']
            if mutation == 'wrong-kind': next(s for s in bad['stages'] if s['id'] == 'drive')['kind'] = 'node'
            with self.subTest(mutation=mutation), self.assertRaises(ValueError): source.matrices(bad, True)

    def test_required_source_job_failure_never_disappears(self):
        for result in ('success', 'failure', 'cancelled', 'timed_out', 'skipped', ''):
            jobs = dict(plan='success', checks='success', sources=result)
            actual = source.job_results(dict(KVL_PRIVATE_SOURCES='true', KVL_JOB_RESULTS=json.dumps(jobs)))
            self.assertEqual(actual, jobs)
            if result != 'success': self.assertTrue(any(v != 'success' for v in actual.values()))
        jobs = dict(plan='success', checks='success', sources='skipped')
        self.assertEqual(source.job_results(dict(KVL_PRIVATE_SOURCES='false', KVL_JOB_RESULTS=json.dumps(jobs))),
                         dict(plan='success', checks='success'))
        jobs['sources'] = 'success'
        with self.assertRaises(ValueError): source.job_results(dict(KVL_PRIVATE_SOURCES='false', KVL_JOB_RESULTS=json.dumps(jobs)))

    def test_workflow_credentials_are_confined_to_two_readonly_stages(self):
        workflow = yaml.safe_load((ROOT / '.github/workflows/kvl-quality-audit-v1.yml').read_text())
        jobs = workflow['jobs']
        self.assertEqual(workflow['permissions'], {'contents': 'read'})
        self.assertEqual(jobs['sources']['permissions'], {'contents': 'read', 'id-token': 'write'})
        self.assertIn('github.workflow_sha == vars.KVL_AUDIT_SOURCE_APPROVED_SHA', jobs['sources']['if'])
        self.assertIn('sources', jobs['audit']['needs'])
        for name, job in jobs.items():
            if name == 'sources': continue
            self.assertNotIn('KVL_GOOGLE_ACCESS_TOKEN', json.dumps(job))
            self.assertNotIn('secrets.KVL_AUDIT_', json.dumps(job))
            self.assertNotIn('id-token', job.get('permissions', {}))
        steps = jobs['sources']['steps']
        auth = next(s for s in steps if s.get('id') == 'google-auth')
        self.assertEqual(auth['with']['access_token_scopes'].split(','),
                         ['https://www.googleapis.com/auth/drive.readonly', 'https://www.googleapis.com/auth/spreadsheets.readonly'])
        self.assertFalse(auth['with']['create_credentials_file'])
        self.assertFalse(auth['with']['export_environment_variables'])
        self.assertIn('KVL_AUDIT_GOOGLE_SERVICE_ACCOUNT', auth['with']['service_account'])
        upload = steps[-1]['with']['path'].splitlines()
        self.assertEqual([p.rsplit('/', 1)[-1] for p in upload], ['checkpoint.json', 'result.json', 'seal.json'])

    def test_cli_does_not_leak_configuration_or_subprocess_failure(self):
        import io
        from contextlib import redirect_stdout
        output = io.StringIO()
        with patch.dict(os.environ, environment(), clear=True), patch.object(source, 'git', side_effect=RuntimeError('private-token-value')), redirect_stdout(output):
            self.assertEqual(source.main(['preflight']), 1)
        self.assertNotIn('private-token-value', output.getvalue())
        self.assertEqual(json.loads(output.getvalue())['reason'], 'SOURCE_PREFLIGHT_ERROR')

    def test_workflow_inventory_includes_job_permissions_and_unknown_defaults(self):
        from scripts.quality_audit.runner import inventory
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            directory = root / '.github/workflows'
            directory.mkdir(parents=True)
            path = directory / 'synthetic.yml'
            for permissions in ({'contents': 'write'}, {'id-token': 'write'}, {'pages': 'write'}):
                path.write_text(yaml.safe_dump(dict(name='synthetic', on={'pull_request': {}},
                    permissions={'contents': 'read'}, jobs={'job': {'permissions': permissions, 'steps': []}})))
                rows, result = inventory(root)
                self.assertEqual(result['outcome'], 'NOT VERIFIED')
                self.assertEqual(rows[0]['job_permissions'][0]['permissions'], permissions)
            path.write_text(yaml.safe_dump(dict(name='synthetic', on={'push': {}}, jobs={'job': {'steps': []}})))
            rows, result = inventory(root)
            self.assertEqual(result['outcome'], 'NOT VERIFIED')
            self.assertEqual(rows[0]['job_permissions'][0]['permissions'], 'repository-default')


if __name__ == '__main__':
    unittest.main()
