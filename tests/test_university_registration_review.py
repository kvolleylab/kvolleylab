"""No cloud credentials, source writes, or network access. Git remotes are disposable local paths."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import yaml

from scripts import university_registration_review as review

ROOT = review.ROOT
WORKFLOWS = {
    'register-skku-player-master': 'skku',
    'register-kyungil-player-master': 'kyungil',
    'build-university-player-master-batch': 'univ',
    'materialize-reviewed-batches': 'materialize',
}


def workflow(key):
    return yaml.safe_load((ROOT / '.github/workflows' / (key + '.yml')).read_bytes())


def identity(sha):
    return dict(GITHUB_EVENT_NAME='workflow_dispatch', GITHUB_REPOSITORY='kvolleylab/kvolleylab',
                GITHUB_REPOSITORY_ID='1267923840', GITHUB_ACTOR_ID='293255989',
                GITHUB_ACTOR='kvolleylab', GITHUB_TRIGGERING_ACTOR='kvolleylab',
                GITHUB_REF='refs/heads/fix/university-registration-2026',
                REVIEWED_SHA=sha, GITHUB_SHA=sha)


class WorkflowBoundary(unittest.TestCase):
    def test_review_jobs_have_no_write_step(self):
        for key, task in WORKFLOWS.items():
            data = workflow(key)
            events = data.get(True, data.get('on'))
            self.assertEqual(set(events), {'pull_request', 'workflow_dispatch'})
            self.assertEqual(events['pull_request'], {'branches': ['main', 'fix/kovo-club-collection-20261213']})
            self.assertTrue(events['workflow_dispatch']['inputs']['reviewed_sha']['required'])
            self.assertEqual(data['permissions'], {'contents': 'read'})
            jobs = data['jobs']
            self.assertEqual(len(jobs), 2)
            job, = [j for k, j in jobs.items() if k != 'apply-reviewed']
            self.assertEqual(job['if'], "github.event_name == 'pull_request'")
            self.assertNotIn('permissions', job)
            self.assertFalse(job['steps'][0]['with']['persist-credentials'])
            self.assertEqual([s.get('uses') for s in job['steps']],
                             ['actions/checkout@v4', 'actions/setup-python@v5', None])
            self.assertEqual(job['steps'][-1], dict(
                name='Verify reviewed university records without writing',
                run=f'python -I -B scripts/university_registration_review.py {task}'))
            self.assertNotIn('token', json.dumps(job).lower())

    def test_writer_is_manual_with_one_scope(self):
        for key, task in WORKFLOWS.items():
            job = workflow(key)['jobs']['apply-reviewed']
            self.assertEqual(job['permissions'], {'contents': 'write'})
            self.assertEqual(job['concurrency'], dict(group='university-registration-2026',
                                                       **{'cancel-in-progress': False}))
            self.assertEqual(job['if'].split(' && '), [
                "github.event_name == 'workflow_dispatch'",
                "github.repository == 'kvolleylab/kvolleylab'",
                "github.repository_id == '1267923840'",
                "github.ref == 'refs/heads/fix/university-registration-2026'",
                "github.actor_id == '293255989'", "github.actor == 'kvolleylab'",
                'github.triggering_actor == github.actor', 'inputs.reviewed_sha == github.sha'])
            steps = job['steps']
            self.assertEqual(steps[0]['with'], {'ref': '${{ github.sha }}', 'persist-credentials': False})
            self.assertNotIn('github.token', json.dumps(steps[:-1]))
            self.assertEqual([s['run'] for s in steps if 'run' in s], [
                f'python -I -B scripts/university_registration_review.py {task} --manual',
                'bash scripts/publish_university_registration.sh'])
            self.assertEqual(steps[2]['env']['REVIEWED_SHA'], '${{ inputs.reviewed_sha }}')

    def test_reject_foreign_stale_and_incomplete_dispatches(self):
        sha = 'a' * 40
        env = identity(sha)
        review.authorize(env, sha)
        for key in env:
            with self.subTest(key=key), self.assertRaises(ValueError):
                review.authorize({k: v for k, v in env.items() if k != key}, sha)
        for value in ['refs/heads/main', 'refs/heads/data/draft-board',
                      'refs/heads/fix/university-registration-2026-x', review.BRANCH.upper()]:
            with self.assertRaises(ValueError):
                review.authorize(dict(env, GITHUB_REF=value), sha)
        for event in ['schedule', 'pull_request', 'pull_request_target', 'push']:
            with self.assertRaises(ValueError):
                review.authorize(dict(env, GITHUB_EVENT_NAME=event), sha)
        with self.assertRaises(ValueError):
            review.authorize(dict(env, REVIEWED_SHA='b' * 40), sha)

    def test_current_four_are_no_ops(self):
        for task in review.TASKS:
            self.assertEqual(review.plan(ROOT, task), {})
            self.assertEqual(review.plan(ROOT, task, manual=True), {})


class LocalOnly(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name).resolve()
        self.work = self.folder / 'work'
        for file in (review.CONFIG, review.MASTER, review.CURRENT,
                     'scripts/university_registration_review.py', 'scripts/publish_university_registration.sh',
                     'scripts/build_university_player_master_batch.py'):
            out = self.work / file
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / file, out)
        shutil.copytree(ROOT / 'data/seed', self.work / 'data/seed')
        for school in review.SCHOOLS:
            name = f'scripts/materialize_{school}_player_batch.py'
            shutil.copyfile(ROOT / name, self.work / name)

    def test_changed_inputs_cannot_be_overwritten(self):
        file = self.work / review.batch('kyungil')
        file.write_bytes(file.read_bytes() + b' ')
        for task in ('kyungil', 'materialize'):
            with self.assertRaisesRegex(ValueError, 'BATCH_NOT_REVIEWED'):
                review.plan(self.work, task, True)
        self.assertTrue(file.read_bytes().endswith(b' '))

    def test_missing_batches_require_dispatch_and_byte_exact_rebuilds(self):
        for task, keys in [('univ', ['univ']), ('materialize', review.SCHOOLS)]:
            expected = {}
            for key in keys:
                path = review.batch(key)
                expected[path] = (self.work / path).read_bytes()
                (self.work / path).unlink()
            with self.assertRaisesRegex(ValueError, 'MISSING_BATCH'):
                review.plan(self.work, task)
            self.assertEqual(review.plan(self.work, task, True), expected)

    def test_earlier_reviewed_prefix_only_and_no_duplicate_append(self):
        target = self.work / review.MASTER
        rows = json.loads(target.read_bytes())
        canonical = json.loads((self.work / review.CURRENT).read_bytes())
        for key, start, end in [('skku', 16, 32), ('kyungil', 78, 95)]:
            target.write_text(json.dumps(rows[:start]))
            with self.assertRaisesRegex(ValueError, 'REGISTRATION_PENDING'):
                review.plan(self.work, key)
            change = review.plan(self.work, key, True)
            self.assertEqual(list(change), [review.MASTER])
            result = json.loads(change[review.MASTER])
            self.assertEqual(result[:start], rows[:start])
            self.assertEqual(len(result), end)
            self.assertEqual([x['identity'] for x in result[start:]],
                             [x['identity'] for x in canonical[start:end]])
            target.write_bytes(change[review.MASTER])
            self.assertEqual(review.plan(self.work, key, True), {})
            target.write_text(json.dumps(rows[:end-1]))
            with self.assertRaisesRegex(ValueError, 'NOT_REVIEWED_PREFIX'):
                review.plan(self.work, key, True)

    def test_unreviewed_profile_or_id_collision_stops(self):
        target = self.work / review.CURRENT
        rows = json.loads(target.read_bytes())
        rows[82]['identity']['name_ko'] = 'synthetic'
        target.write_text(json.dumps(rows))
        with self.assertRaisesRegex(ValueError, 'CURRENT_BLOCK_CHANGED'):
            review.plan(self.work, 'kyungil', True)
        rows[82]['system']['player_id'] = rows[81]['system']['player_id']
        target.write_text(json.dumps(rows))
        with self.assertRaisesRegex(ValueError, 'MASTER_ID_SEQUENCE'):
            review.plan(self.work, 'kyungil', True)

    def git(self, *args):
        return subprocess.check_output(['git', *args], cwd=self.work, stderr=subprocess.PIPE).decode().strip()

    def run_local(self, *command, env, ok=True):
        result = subprocess.run(command, cwd=self.work, capture_output=True, timeout=20,
                                env=dict(env, PATH=os.environ['PATH'], HOME=str(self.folder),
                                         GIT_ALLOW_PROTOCOL='file', GIT_CONFIG_NOSYSTEM='1'))
        self.assertEqual(result.returncode == 0, ok, result.stderr.decode()[-250:])

    def test_local_publish_is_scoped_and_rejects_moved_remote(self):
        # No external remotes, tokens, branch changes or writes to the real project.
        self.git('init', '-q', '-b', 'main')
        self.git('add', '.')
        self.git('-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
                 'commit', '-qm', 'base')
        base = self.git('rev-parse', 'HEAD')
        self.git('checkout', '-qb', review.BRANCH.removeprefix('refs/heads/'))
        (self.work / review.batch('univ')).unlink()
        self.git('-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
                 'commit', '-qam', 'missing')
        sha = self.git('rev-parse', 'HEAD')
        remote = str(self.folder / 'local.git')
        self.git('clone', '--bare', '.', remote)
        self.git('remote', 'add', 'origin', remote)
        env = identity(sha)
        generate = (sys.executable, '-I', '-B', 'scripts/university_registration_review.py', 'univ', '--manual')
        publish = ('bash', 'scripts/publish_university_registration.sh')
        self.run_local(*generate, env=dict(env, GITHUB_REF='refs/heads/main'), ok=False)
        self.assertEqual(sha, self.git('rev-parse', 'HEAD'))
        self.run_local(*generate, env=env)
        self.assertEqual(self.git('diff', '--name-only', sha, 'HEAD'), review.batch('univ'))
        self.run_local(*publish, env=dict(env, GITHUB_EVENT_NAME='pull_request'), ok=False)
        self.run_local(*publish, env=dict(env, REVIEWED_SHA=base), ok=False)
        self.run_local(*publish, env=dict(env, GITHUB_REF='refs/heads/main'), ok=False)
        self.run_local(*publish, env=env)
        self.run_local(*publish, env=env, ok=False)
        self.assertEqual(self.git('--git-dir', remote, 'rev-parse', 'main'), base)
        self.assertEqual(self.git('--git-dir', remote, 'rev-parse', review.BRANCH),
                         self.git('rev-parse', 'HEAD'))
        self.run_local(*generate, env=identity(self.git('rev-parse', 'HEAD')))
        self.assertEqual(self.git('rev-parse', 'HEAD^'), sha)
