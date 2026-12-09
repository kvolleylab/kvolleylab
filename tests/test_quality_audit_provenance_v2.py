"""Release candidates need authenticated provenance, approved source and a full PASS."""
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
import zipfile

from scripts.quality_audit import pipeline_v2 as pipeline
from scripts.quality_audit import release_provenance_v2 as provenance
from test_quality_audit_release_v2 import passing_artifact

NOW = datetime(2026, 12, 1, tzinfo=timezone.utc)


class Source:
    def verify(self, policy):
        provenance.require(policy['identity']['implementation_digest'] == 'e' * 64,
                           'UNTRUSTED_AUDIT_IMPLEMENTATION')
        provenance.require(policy['workflow']['sha256'] == 'f' * 64, 'UNTRUSTED_WORKFLOW_SOURCE')


class Client:
    authoritative = True  # A deterministic synthetic HTTPS server, never used by the CLI.

    def __init__(self, responses, archive):
        self.responses, self.data = responses, archive
        self.calls, self.replies = [], {}
        self.archives = {}
        self.archive_calls = []

    def json(self, path):
        self.calls.append(path)
        value = self.responses[path]
        count = self.replies.get(path, 0)
        self.replies[path] = count + 1
        if callable(value):
            value = value(count)
        return deepcopy(value)

    def archive(self, repository, artifact_id):
        self.archive_calls.append(artifact_id)
        return self.data if artifact_id == 500 else self.archives[artifact_id]


def fixture(directory):
    plan = passing_artifact(directory)
    identity = pipeline.identity(plan)
    identity.update(run_id='100', live=True)
    for name in ('report.json', 'release-gate.json'):
        value = json.loads((directory / name).read_text())
        value['identity'] = identity
        pipeline.atomic_json(directory / name, value)
    reseal(directory)
    policy = dict(schema_version=1, identity=identity, repository=dict(full_name='example/project', id=1),
                  workflow=dict(id=2, path=provenance.WORKFLOW_PATH, sha256='f' * 64),
                  run=dict(id=100, attempt=1, event='pull_request', head_branch='fix/candidate',
                           actor=dict(id=3, login='approved-owner'), triggering_actor=dict(id=3, login='approved-owner')),
                  pull_request_number=4, artifact_id=500, check_app_id=15368, base_ref='main',
                  optional_jobs=['notify'])
    prefix = '/repos/example/project'
    repo = policy['repository']
    run = dict(id=100, run_attempt=1, workflow_id=2, path=provenance.WORKFLOW_PATH,
               repository=repo, head_repository=repo, event='pull_request', head_branch='fix/candidate',
               head_sha=identity['head_sha'], status='completed', conclusion='success',
               actor=policy['run']['actor'], triggering_actor=policy['run']['triggering_actor'],
               pull_requests=[dict(number=4,
                                   head=dict(sha=identity['head_sha'], ref='fix/candidate', repo=dict(id=1)),
                                   base=dict(sha=identity['base_sha'], ref='main', repo=dict(id=1)))],
               check_suite_id=77, referenced_workflows=[])
    pr = dict(number=4, state='open', merged=False, merge_commit_sha=identity['commit_sha'],
              head=dict(sha=identity['head_sha'], ref='fix/candidate', repo=repo),
              base=dict(sha=identity['base_sha'], ref='main', repo=repo))
    paths = dict(run=f'{prefix}/actions/runs/100', pr=f'{prefix}/pulls/4',
                 base=f'{prefix}/git/ref/heads/main', workflow=f'{prefix}/actions/workflows/2',
                 jobs=f'{prefix}/actions/runs/100/attempts/1/jobs?per_page=100&page=1',
                 artifacts=f'{prefix}/actions/runs/100/artifacts?per_page=100&page=1',
                 commit=f'{prefix}/git/commits/{identity["commit_sha"]}')
    responses = {paths['run']: run, paths['pr']: pr,
                 paths['workflow']: dict(id=2, path=provenance.WORKFLOW_PATH, state='active'),
                 paths['base']: dict(ref='refs/heads/main', object=dict(type='commit', sha=identity['base_sha'])),
                 paths['commit']: dict(sha=identity['commit_sha'], tree=dict(sha=identity['tree_sha']),
                                       parents=[dict(sha=identity['base_sha']), dict(sha=identity['head_sha'])])}
    jobs = []
    for number, name in enumerate(['plan', 'Audit / synthetic', 'KVL Quality Audit / Final gate', 'notify'], 10):
        conclusion = 'skipped' if name == 'notify' else 'success'
        check_path = f'{prefix}/check-runs/{number + 1000}'
        jobs.append(dict(id=number, name=name, run_id=100, run_attempt=1, head_sha=identity['head_sha'],
                         status='completed', conclusion=conclusion, check_run_url='https://api.github.com' + check_path))
        responses[check_path] = dict(id=number + 1000, name=name, head_sha=identity['head_sha'],
                                     status='completed', conclusion=conclusion, app=dict(id=15368),
                                     check_suite=dict(id=77), details_url=f'https://github.com/example/project/actions/runs/100/job/{number}')
    data = pack(directory)
    report = json.loads((directory / 'report.json').read_text())
    stage_result = dict(report['stages'][0], identity=identity,
                        checks=[dict(row, findings=[], covered_entities=[]) for row in report['checks']])
    raw_stage = pipeline.canonical(stage_result) + b'\n'
    stage_digest = hashlib.sha256(raw_stage).hexdigest()
    archives = {501: pack_values({'plan.json': pipeline.canonical(dict(plan, **identity))}),
                502: pack_values({'result.json': raw_stage, 'checkpoint.json': raw_stage,
                                  'seal.json': pipeline.canonical(dict(result_sha256=stage_digest, checkpoint_sha256=stage_digest))})}
    artifacts = []
    for artifact_id, name in enumerate(['kvl-quality-audit-100-1', 'kvl-audit-plan-100-1', 'kvl-audit-stage-100-1-synthetic'], 500):
        body = data if artifact_id == 500 else archives[artifact_id]
        artifacts.append(dict(id=artifact_id, name=name, expired=False, expires_at='2027-01-01T00:00:00Z',
                              size_in_bytes=len(body), digest='sha256:' + hashlib.sha256(body).hexdigest(),
                              workflow_run=dict(id=100, head_sha=identity['head_sha'], repository_id=1, head_repository_id=1)))
    responses[paths['jobs']] = dict(total_count=len(jobs), jobs=jobs)
    responses[paths['artifacts']] = dict(total_count=len(artifacts), artifacts=artifacts)
    client = Client(responses, data)
    client.archives = archives
    return policy, client, paths


def reseal(directory):
    pipeline.atomic_json(directory / 'report-seal.json', {name: pipeline.file_digest(directory / name)
                         for name in provenance.report_gate.REQUIRED_FILES})
    gate = json.loads((directory / 'release-gate.json').read_text())
    gate['report_seal_sha256'] = pipeline.file_digest(directory / 'report-seal.json')
    pipeline.atomic_json(directory / 'release-gate.json', gate)


def pack(directory):
    return pack_values({name: (directory / name).read_bytes() for name in provenance.FILES})


def pack_values(values):
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for name, value in values.items():
            archive.writestr(name, value)
    return output.getvalue()


class Provenance(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)
        self.reset()

    def reset(self):
        self.policy, self.client, self.paths = fixture(self.directory)

    def result(self):
        return provenance.verify(self.client, self.policy, Source(), NOW)

    def blocked(self, code=None):
        result = self.result()
        self.assertEqual(result['outcome'], 'BLOCKED', result)
        self.assertFalse(result['release_authorized'])
        if code:
            self.assertIn(code, result['blockers'])

    def mutate(self, target, function):
        function(self.client.responses[self.paths[target]])

    def repack(self):
        self.client.data = pack(self.directory)
        metadata = self.client.responses[self.paths['artifacts']]['artifacts'][0]
        metadata.update(size_in_bytes=len(self.client.data), digest='sha256:' + hashlib.sha256(self.client.data).hexdigest())

    def test_synthetic_complete_trusted_run_passes_but_never_authorizes_release(self):
        result = self.result()
        self.assertEqual(result, dict(outcome='PASS', blockers=[], check_count=2,
                                     job_count=4, artifact_count=3, release_authorized=False))
        for field in ['base', 'pr', 'run']:
            self.assertEqual(self.client.calls.count(self.paths[field]), 2)

    def manual_source_run(self):
        self.policy['run']['event'] = 'workflow_dispatch'
        self.policy['run']['actor']['login'] = 'example'
        self.policy['run']['triggering_actor']['login'] = 'example'
        self.policy['source_approval'] = dict(reviewed_sha=self.policy['identity']['head_sha'],
                                             owner=deepcopy(self.policy['run']['actor']), private_sources=True)
        self.client.responses[self.paths['run']].update(event='workflow_dispatch', pull_requests=[])
        head_path = '/repos/example/project/git/commits/' + self.policy['identity']['head_sha']
        self.client.responses[head_path] = dict(sha=self.policy['identity']['head_sha'],
                                                tree=dict(sha=self.policy['identity']['tree_sha']))
        return head_path

    def test_explicit_owner_approved_manual_source_run_keeps_full_provenance(self):
        self.manual_source_run()
        result = self.result()
        self.assertEqual(result['outcome'], 'PASS', result)
        self.assertFalse(result['release_authorized'])
        self.assertEqual(self.client.calls.count(self.paths['pr']), 2)
        self.assertEqual(self.client.calls.count(self.paths['base']), 2)

    def test_manual_source_without_independent_approval_or_reviewed_tree_blocks(self):
        for change in ('approval-missing', 'approval-sha', 'owner', 'private-disabled', 'head-tree', 'merge-parent', 'pr-head', 'base'):
            self.reset()
            head_path = self.manual_source_run()
            if change == 'approval-missing': del self.policy['source_approval']
            if change == 'approval-sha': self.policy['source_approval']['reviewed_sha'] = '0' * 40
            if change == 'owner': self.policy['source_approval']['owner']['login'] = 'other'
            if change == 'private-disabled': self.policy['source_approval']['private_sources'] = False
            if change == 'head-tree': self.client.responses[head_path]['tree']['sha'] = '0' * 40
            if change == 'merge-parent': self.client.responses[self.paths['commit']]['parents'][1]['sha'] = '0' * 40
            if change == 'pr-head': self.client.responses[self.paths['pr']]['head']['sha'] = '0' * 40
            if change == 'base': self.client.responses[self.paths['base']]['object']['sha'] = '0' * 40
            with self.subTest(change=change): self.blocked()

    def test_source_approval_cannot_be_attached_to_an_ordinary_pr_run(self):
        self.policy['source_approval'] = dict(reviewed_sha=self.policy['identity']['head_sha'])
        self.blocked('SOURCE_APPROVAL_EVENT_MISMATCH')

    def test_same_name_other_workflow_repository_actor_or_attempt_blocks(self):
        mutations = [lambda r: r.update(workflow_id=999), lambda r: r.update(path='.github/workflows/forged.yml'),
                     lambda r: r.update(run_attempt=2), lambda r: r.update(repository=dict(id=999, full_name='example/project')),
                     lambda r: r.update(head_repository=dict(id=999, full_name='attacker/fork')),
                     lambda r: r.update(actor=dict(id=999, login='approved-owner')),
                     lambda r: r.update(triggering_actor=dict(id=999, login='approved-owner')),
                     lambda r: r.update(event='pull_request_target'), lambda r: r.update(head_sha='0' * 40),
                     lambda r: r['pull_requests'][0]['base'].update(sha='0' * 40),
                     lambda r: r.update(referenced_workflows=[{'path': 'attacker/reusable.yml'}]),
                     lambda r: r['repository'].update(id=True)]
        for mutation in mutations:
            self.reset(); self.mutate('run', mutation); self.blocked()

    def test_failure_incomplete_skipped_cancelled_timed_out_run_or_job_blocks(self):
        for status in ['failure', 'cancelled', 'timed_out', 'neutral', 'skipped', None]:
            self.reset(); self.mutate('run', lambda r: r.update(conclusion=status)); self.blocked('RUN_NOT_SUCCESS')
            self.reset(); self.mutate('jobs', lambda r: r['jobs'][1].update(conclusion=status)); self.blocked('JOB_NOT_SUCCESS')
        self.reset(); self.mutate('jobs', lambda r: r['jobs'][1].update(status='in_progress')); self.blocked()

    def test_pr_merge_tree_parent_and_base_must_match_independent_policy(self):
        mutations = [('pr', lambda r: r.update(merge_commit_sha='0' * 40)),
                     ('pr', lambda r: r['head'].update(sha='0' * 40)),
                     ('pr', lambda r: r['base'].update(sha='0' * 40)),
                     ('pr', lambda r: r.update(merged=True)),
                     ('commit', lambda r: r['tree'].update(sha='0' * 40)),
                     ('commit', lambda r: r['parents'].reverse()),
                     ('base', lambda r: r['object'].update(sha='0' * 40))]
        for target, mutation in mutations:
            self.reset(); self.mutate(target, mutation); self.blocked()

    def test_base_pr_or_attempt_moving_during_download_blocks(self):
        for target, mutation in [('base', lambda r: r['object'].update(sha='0' * 40)),
                                 ('pr', lambda r: r['head'].update(sha='0' * 40)),
                                 ('run', lambda r: r.update(run_attempt=2))]:
            self.reset()
            before = deepcopy(self.client.responses[self.paths[target]])
            after = deepcopy(before); mutation(after)
            self.client.responses[self.paths[target]] = lambda n: before if n == 0 else after
            self.blocked()

    def test_missing_duplicate_unknown_job_and_duplicate_check_identity_block(self):
        mutations = [lambda r: (r['jobs'].pop(1), r.update(total_count=3)),
                     lambda r: r['jobs'][1].update(name='plan'),
                     lambda r: r['jobs'][1].update(id=10),
                     lambda r: r['jobs'][1].update(name='a forged check'),
                     lambda r: r['jobs'][1].update(check_run_url='https://attacker.test/secret'),
                     lambda r: r['jobs'][1].update(run_attempt=2)]
        for mutate in mutations:
            self.reset(); self.mutate('jobs', mutate); self.blocked()

    def test_same_check_name_wrong_app_suite_job_or_commit_blocks(self):
        for mutate in [lambda r: r['app'].update(id=999), lambda r: r['check_suite'].update(id=999),
                       lambda r: r.update(head_sha='0' * 40), lambda r: r.update(details_url='https://github.com/example/project/actions/runs/100/job/999'),
                       lambda r: r.update(conclusion='neutral')]:
            self.reset(); mutate(self.client.responses['/repos/example/project/check-runs/1012']); self.blocked()

    def test_untrusted_audit_source_or_workflow_rejected_even_with_passing_report(self):
        self.policy['workflow']['sha256'] = '0' * 64
        self.blocked('UNTRUSTED_WORKFLOW_SOURCE')
        self.reset(); self.policy['identity']['implementation_digest'] = '0' * 64
        self.blocked('UNTRUSTED_AUDIT_IMPLEMENTATION')

    def test_missing_duplicate_expired_mixed_run_or_digestless_artifact_blocks(self):
        mutations = [lambda r: (r['artifacts'].pop(), r.update(total_count=2)),
                     lambda r: r['artifacts'][1].update(name='kvl-quality-audit-100-1'),
                     lambda r: r['artifacts'][1].update(id=500),
                     lambda r: r['artifacts'][0].update(expired=True),
                     lambda r: r['artifacts'][0].update(expires_at='2026-11-01T00:00:00Z'),
                     lambda r: r['artifacts'][0].pop('digest'),
                     lambda r: r['artifacts'][0]['workflow_run'].update(id=101),
                     lambda r: r['artifacts'][2]['workflow_run'].update(head_repository_id=999)]
        for mutate in mutations:
            self.reset(); self.mutate('artifacts', mutate); self.blocked()

    def test_artifact_only_tamper_and_resealed_reduced_or_failed_report_block(self):
        self.client.data += b'changed'
        self.blocked('ARTIFACT_SIZE_MISMATCH')
        self.reset(); self.client.data = b'X' + self.client.data[1:]
        self.blocked('ARTIFACT_DIGEST_MISMATCH')
        for mutate in [lambda r: r['checks'][0].update(outcome='FAIL'),
                       lambda r: r['checks'][0].update(complete=False),
                       lambda r: r.update(manifest=[]),
                       lambda r: r['identity'].update(base_sha='0' * 40)]:
            self.reset()
            path = self.directory / 'report.json'
            value = json.loads(path.read_text()); mutate(value); pipeline.atomic_json(path, value)
            reseal(self.directory); self.repack(); self.blocked()

    def test_plan_and_stage_archive_bytes_checkpoint_and_final_consistency_are_required(self):
        for artifact_id in (501, 502):
            self.reset()
            self.client.archives[artifact_id] += b'tampered'
            self.blocked('ARTIFACT_SIZE_MISMATCH')
        for modification in ('checkpoint', 'resealed-result', 'plan'):
            self.reset()
            artifact_id = 501 if modification == 'plan' else 502
            with zipfile.ZipFile(io.BytesIO(self.client.archives[artifact_id])) as archive:
                values = {name: archive.read(name) for name in archive.namelist()}
            if modification == 'plan':
                plan = json.loads(values['plan.json']); plan['base_sha'] = '0' * 40
                values['plan.json'] = pipeline.canonical(plan)
            else:
                row = json.loads(values['result.json']); row['checks'][0]['count'] = 999
                values['result.json'] = pipeline.canonical(row)
                if modification == 'resealed-result':
                    values['checkpoint.json'] = values['result.json']
                values['seal.json'] = pipeline.canonical(dict(result_sha256=hashlib.sha256(values['result.json']).hexdigest(),
                    checkpoint_sha256=hashlib.sha256(values['checkpoint.json']).hexdigest()))
            body = pack_values(values)
            self.client.archives[artifact_id] = body
            metadata = next(a for a in self.client.responses[self.paths['artifacts']]['artifacts'] if a['id'] == artifact_id)
            metadata.update(size_in_bytes=len(body), digest='sha256:' + hashlib.sha256(body).hexdigest())
            self.blocked({'checkpoint': 'STAGE_EVIDENCE_NOT_PASS', 'resealed-result': 'REPORT_STAGE_RESULT_MISMATCH',
                          'plan': 'PLAN_ARTIFACT_MISMATCH'}[modification])

    def test_archive_path_traversal_duplicate_or_symlink_blocks(self):
        for name, mode in [('../report.json', None), ('report.json', None), ('extra', 0o120777)]:
            self.reset()
            stream = io.BytesIO(self.client.data)
            with zipfile.ZipFile(stream, 'a') as archive:
                info = zipfile.ZipInfo(name)
                if mode:
                    info.external_attr = mode << 16
                with self.assertWarns(UserWarning) if name == 'report.json' else __import__('contextlib').nullcontext():
                    archive.writestr(info, b'x')
            self.client.data = stream.getvalue()
            row = self.client.responses[self.paths['artifacts']]['artifacts'][0]
            row.update(size_in_bytes=len(self.client.data), digest='sha256:' + hashlib.sha256(self.client.data).hexdigest())
            self.blocked('ZIP_FILE_SET_INVALID')

    def test_required_filename_symlink_encryption_ratio_and_individual_size_block(self):
        import struct
        for scenario in ('symlink', 'encrypted', 'ratio', 'individual-size'):
            self.reset()
            stream = io.BytesIO()
            with zipfile.ZipFile(stream, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
                for name in provenance.FILES:
                    info = zipfile.ZipInfo(name)
                    info.compress_type = zipfile.ZIP_DEFLATED
                    if name == 'report.json' and scenario == 'symlink':
                        info.external_attr = 0o120777 << 16
                    value = b'A' * 100_000 if name == 'report.json' and scenario == 'ratio' else (self.directory / name).read_bytes()
                    archive.writestr(info, value)
            body = bytearray(stream.getvalue())
            if scenario == 'encrypted':
                for signature, offset in [(b'PK\x03\x04', 6), (b'PK\x01\x02', 8)]:
                    index = body.index(signature) + offset
                    flags = struct.unpack_from('<H', body, index)[0]
                    struct.pack_into('<H', body, index, flags | 1)
            self.client.data = bytes(body)
            metadata = self.client.responses[self.paths['artifacts']]['artifacts'][0]
            metadata.update(size_in_bytes=len(body), digest='sha256:' + hashlib.sha256(body).hexdigest())
            with patch.object(provenance.report_gate, 'MAX_ARTIFACT_BYTES', 100 if scenario == 'individual-size' else 12_000_000):
                self.blocked('ZIP_MEMBER_INVALID')

    def test_whole_run_resource_budgets_block_before_excess_download_or_expansion(self):
        total_zip = sum(a['size_in_bytes'] for a in self.client.responses[self.paths['artifacts']]['artifacts'])
        with patch.object(provenance, 'MAX_TOTAL_ZIP_BYTES', total_zip - 1):
            self.blocked('ARTIFACT_TOTAL_SIZE_LIMIT')
        self.assertEqual(self.client.archive_calls, [500])  # Plan/stages never downloaded.
        self.reset()
        total_expansion = 0
        for data in [self.client.data, *self.client.archives.values()]:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                total_expansion += sum(member.file_size for member in archive.infolist())
        with patch.object(provenance, 'MAX_TOTAL_UNCOMPRESSED_BYTES', total_expansion - 1):
            self.blocked('ARTIFACT_EXPANSION_LIMIT')
        self.reset()
        with patch.object(provenance, 'MAX_STAGES', 0):
            self.blocked('STAGE_COUNT_LIMIT')
        self.assertEqual(self.client.archive_calls, [500])
        self.reset()
        with patch.object(provenance, 'MAX_TOTAL_UNCOMPRESSED_BYTES', 1), \
             patch.object(zipfile.ZipFile, 'read', side_effect=AssertionError('extraction should not begin')):
            self.blocked('ARTIFACT_EXPANSION_LIMIT')
        self.reset()
        self.mutate('artifacts', lambda r: r.update(total_count=513))
        self.blocked('COLLECTION_INVALID')
        self.assertEqual(self.client.archive_calls, [])

    def test_collection_pagination_never_accepts_missing_or_inconsistent_pages(self):
        path = '/repos/example/project/actions/runs/100/artifacts'
        rows = [dict(id=n) for n in range(1, 102)]
        client = Client({path + '?per_page=100&page=1': dict(total_count=101, artifacts=rows[:100]),
                         path + '?per_page=100&page=2': dict(total_count=101, artifacts=rows[100:])}, b'')
        self.assertEqual(len(provenance.collection(client, path, 'artifacts')), 101)
        for second in [dict(total_count=100, artifacts=[]), dict(total_count=101, artifacts=[]),
                       dict(total_count=101, artifacts=[dict(id=1)])]:
            client.responses[path + '?per_page=100&page=2'] = second
            with self.assertRaises(provenance.Rejected):
                provenance.collection(client, path, 'artifacts')

    def test_saved_metadata_cannot_be_authoritative_and_output_is_sanitized(self):
        self.client.authoritative = False
        result = self.result()
        self.assertEqual(result['outcome'], 'BLOCKED')
        self.assertEqual(result['replay_outcome'], 'PASS')
        self.assertIn('OFFLINE_REPLAY_NOT_AUTHORITATIVE', result['blockers'])
        self.client.responses[self.paths['run']] = 'secret-token-do-not-print'
        result = self.result()
        self.assertNotIn('secret-token', json.dumps(result))
        self.assertNotIn(str(self.directory), json.dumps(result))

    def test_cli_missing_policy_fails_without_echoing_sensitive_path(self):
        stream = io.StringIO()
        with redirect_stdout(stream):
            code = provenance.main(['--policy', str(self.directory / 'private-token'), '--source-repo', str(self.directory)])
        self.assertEqual(code, 1)
        self.assertNotIn('private-token', stream.getvalue())
        self.assertFalse(json.loads(stream.getvalue())['release_authorized'])


class SourceAndTransport(unittest.TestCase):
    def test_git_object_digest_ignores_worktree_and_rejects_changed_approved_hash(self):
        # Isolated object database; no branch, commit or remote mutation in the real repository.
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(['git', 'init', '-q', directory], check=True)
            files = {provenance.WORKFLOW_PATH: b'name: trusted\n',
                     'scripts/quality_audit/requirements.txt': b'',
                     'scripts/quality_audit/runner.py': b'# approved\n',
                     'config/quality-audit/retired-inputs-v1.json': b'{"status":"APPLIED"}\n',
                     'tests/fixtures/evidence.json': b'{}', 'scripts/helper.py': b'# helper\n',
                     'index.html': b'not implementation'}
            for name, value in files.items():
                path = root / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(value)
            subprocess.run(['git', 'add', '.'], cwd=root, check=True)
            tree = subprocess.check_output(['git', 'write-tree'], cwd=root, text=True).strip()
            env = dict(__import__('os').environ, GIT_AUTHOR_NAME='Synthetic', GIT_AUTHOR_EMAIL='synthetic@example.test',
                       GIT_COMMITTER_NAME='Synthetic', GIT_COMMITTER_EMAIL='synthetic@example.test')
            commit = subprocess.check_output(['git', 'commit-tree', tree], cwd=root, input='fixture\n', text=True, env=env).strip()
            expected = pipeline.digest(sorted((name, hashlib.sha256(value).hexdigest()) for name, value in files.items()
                                              if provenance.implementation_path(name)))
            self.assertEqual(expected, pipeline.implementation_digest(root))
            self.assertTrue(provenance.implementation_path('config/quality-audit/retired-inputs-v1.json'))
            self.assertFalse(provenance.implementation_path('config/unrelated.json'))
            self.assertFalse(provenance.implementation_path('config/quality-audit/nested/unreviewed.json'))
            policy = dict(identity=dict(commit_sha=commit, tree_sha=tree, implementation_digest=expected),
                          workflow=dict(sha256=hashlib.sha256(files[provenance.WORKFLOW_PATH]).hexdigest()))
            (root / 'scripts/quality_audit/runner.py').write_text('malicious working copy')
            (root / 'config/quality-audit/retired-inputs-v1.json').write_text('malicious working copy')
            provenance.GitObjects(root).verify(policy)
            policy['identity']['implementation_digest'] = pipeline.digest(sorted((name, hashlib.sha256(value).hexdigest()) for name, value in files.items()
                if provenance.implementation_path(name) and not name.startswith('config/quality-audit/')))
            with self.assertRaisesRegex(provenance.Rejected, 'UNTRUSTED_AUDIT_IMPLEMENTATION'):
                provenance.GitObjects(root).verify(policy)
            policy['identity']['implementation_digest'] = '0' * 64
            with self.assertRaisesRegex(provenance.Rejected, 'UNTRUSTED_AUDIT_IMPLEMENTATION'):
                provenance.GitObjects(root).verify(policy)
            with patch.object(provenance, 'MAX_SOURCE_OBJECT_BYTES', 1):
                with self.assertRaisesRegex(provenance.Rejected, 'SOURCE_TOO_LARGE'):
                    provenance.GitObjects(root).verify(policy)
            with patch.object(provenance, 'MAX_TOTAL_SOURCE_BYTES', 1):
                with self.assertRaisesRegex(provenance.Rejected, 'SOURCE_TOTAL_SIZE_LIMIT'):
                    provenance.GitObjects(root).verify(policy)

    def test_http_metadata_budget_is_cumulative_across_requests(self):
        class Response:
            status, headers = 200, {}
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self, size): return b'{}'[:size]
        class Opener:
            def open(self, request, timeout): return Response()
        client = provenance.GitHubGET(opener=Opener())
        with patch.object(provenance, 'MAX_METADATA_BYTES', 3):
            self.assertEqual(client.json('/repos/example/project'), {})
            with self.assertRaisesRegex(provenance.Rejected, 'HTTP_BODY_TOO_LARGE'):
                client.json('/repos/example/project')

    def test_get_only_redirect_never_sends_token_to_storage(self):
        class Response:
            status, headers = 200, {}
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self, size): return b'zip'
        class Opener:
            def __init__(self, redirect): self.requests, self.redirect = [], redirect
            def open(self, request, timeout):
                self.requests.append(request)
                if len(self.requests) == 1:
                    raise HTTPError(request.full_url, 302, 'redirect', {'Location': self.redirect}, None)
                return Response()
        opener = Opener('https://safe.blob.core.windows.net/container/archive?signature=private')
        client = provenance.GitHubGET('private-token', opener)
        self.assertEqual(client.archive('example/project', 1), b'zip')
        self.assertEqual([r.method for r in opener.requests], ['GET', 'GET'])
        self.assertEqual(opener.requests[0].get_header('Authorization'), 'Bearer private-token')
        self.assertIsNone(opener.requests[1].get_header('Authorization'))
        for target in ['http://safe.blob.core.windows.net/x', 'https://api.github.com.evil.test/x',
                       'https://safe.blob.core.windows.net.evil.test/x', 'https://user:pw@safe.blob.core.windows.net/x']:
            with self.assertRaises(provenance.Rejected):
                provenance.GitHubGET('private-token', Opener(target)).archive('example/project', 1)


if __name__ == '__main__':
    unittest.main()
