"""Offline regression only. A matching baseline does not clear any audit finding."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import yaml

from scripts import kvl_publish_scope as gate
from scripts.quality_audit.runner import inventory

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / '.github/workflows'
STEPS = {
    'notices': ('kovo-official-notices-collector', 'collect'),
    'matches': ('vleague-auto-update-v1', 'publish'),
    'player': ('vleague-auto-update-v1', 'player_master_pilot'),
}


def commit_script(name):
    file, job = STEPS[name]
    steps = yaml.safe_load((WORKFLOWS / (file + '.yml')).read_bytes())['jobs'][job]['steps']
    script, = [step['run'] for step in steps if 'git push origin HEAD:main' in step.get('run', '')]
    commit, = [step for step in steps if step.get('id') == 'commit']
    push = next(step for step in steps if step.get('run') == script)
    if steps.index(push) != steps.index(commit) + 1:
        raise ValueError('Push must follow scope-checked commit')
    return commit['run'] + '\n' + script



class ScheduledCommitTests(unittest.TestCase):
    """Use only a temporary local index with synthetic file contents and no remotes."""
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.git('init', '-q')
        self.protected = 'data/master/player_master.json'
        self.put(self.protected)
        self.git('commit', '-qm', 'fixture')

    def git(self, *args):
        return subprocess.check_output(['git', '-c', 'user.name=Tester', '-c',
            'user.email=test@example.invalid', *args], cwd=self.root)

    def put(self, path, text='{}'):
        p = self.root / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        self.git('add', '--', path)

    def test_gate_follows_staging_and_precedes_every_commit(self):
        for name in STEPS:
            script = commit_script(name)
            cmd = 'python -B scripts/kvl_publish_scope.py ' + name
            self.assertEqual(script.splitlines().count(cmd), 1)
            before, after = script.split(cmd)
            self.assertIn('git diff --cached --quiet', after)
            self.assertNotIn('git commit', before)
            self.assertNotIn('git add', after)
            self.assertLess(after.index('git commit'), after.index('git push'))
            if name == 'matches':
                self.assertIn("'add', '--', *CONTEXT.data_paths.values(), CONTEXT.state_path", before)
            else:
                staged = {arg for line in before.splitlines() if line.strip().startswith('git add ')
                          for arg in line.split() if arg.startswith('data/')}
                self.assertEqual(staged, gate.scope(name, self.root))

    def test_clean_index_and_every_normal_output(self):
        for name, count in [('notices', 13), ('player', 3), ('matches', 3)]:
            self.assertEqual(gate.verify(name, self.root), 0)
            for path in gate.scope(name, self.root):
                self.put(path)
            self.assertEqual(gate.verify(name, self.root), count)
            self.git('commit', '-qm', 'normal')
            for path in gate.scope(name, self.root):
                self.put(path, '{"next":1}')
            self.assertEqual(gate.verify(name, self.root), count)
            self.git('commit', '-qm', 'update')

    def test_pre_staged_master_is_invisible_to_worktree_check_but_blocks_all_three(self):
        self.put(self.protected, '{"fixture":true}')
        for name in STEPS:
            with self.subTest(name=name):
                output = sorted(gate.scope(name, self.root))[0]
                self.put(output)
                self.assertEqual(self.git('diff', '--name-only'), b'')
                self.assertEqual(set(self.git('diff', '--cached', '--name-only').decode().splitlines()),
                                 {output, self.protected})
                previous = self.git('write-tree')
                result = subprocess.run([sys.executable, '-B', str(ROOT / 'scripts/kvl_publish_scope.py'),
                                         name], cwd=self.root, capture_output=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(b'Blocked data commit', result.stderr)
                self.assertNotIn(self.protected.encode(), result.stderr)
                self.assertEqual(self.git('write-tree'), previous)
                self.git('reset', '-q', '--', output)

    def test_rosters_can_never_travel_with_match_commits(self):
        self.put(sorted(gate.ROSTERS)[0])
        self.assertEqual(gate.verify('notices', self.root), 1)
        self.assertEqual(gate.verify('player', self.root), 1)
        with self.assertRaises(ValueError):
            gate.verify('matches', self.root)

    def test_no_cross_publication_of_event_and_notice_records(self):
        for name, other in [('notices', 'player'), ('player', 'notices')]:
            path = sorted(gate.scope(name, self.root) - gate.ROSTERS)[0]
            self.put(path)
            with self.assertRaises(ValueError):
                gate.verify(other, self.root)
            self.git('reset', '-q', '--', path)

    def test_no_delete_executable_or_symlink_even_at_an_expected_path(self):
        path = sorted(gate.ROSTERS)[0]
        self.put(path)
        self.git('commit', '-qm', 'roster')
        self.git('rm', '-q', path)
        with self.assertRaises(ValueError):
            gate.verify('player', self.root)
        (self.root / path).parent.mkdir(parents=True, exist_ok=True)
        (self.root / path).symlink_to(self.root / self.protected)
        self.git('add', path)
        with self.assertRaises(ValueError):
            gate.verify('player', self.root)
        (self.root / path).unlink()
        self.put(path)
        self.git('update-index', '--chmod=+x', path)
        with self.assertRaises(ValueError):
            gate.verify('player', self.root)

    def test_reject_rename_and_embedded_newline(self):
        self.git('mv', self.protected, 'unexpected\nfile')
        with self.assertRaises(ValueError):
            gate.verify('notices', self.root)


# Snapshot of complete workflow files, including trigger filters, conditions and steps.
# A change requires a new comparison. Never use this as release authorization.
WRITERS = {
    'build-university-player-master-batch.yml': (
        'a978c9bac7f59aebe36d7bf4cada41b30ea278ad270ea6c0f7006483c16ae545',
        {'apply-reviewed': ['contents']}),
    'international-country-index-review-v1.yml': (
        '92f52c38e4a5dbbee19e3c886531defaa17ce9a124a4ca6dc41721a40c894a7f',
        {'derive-and-propose': ['contents', 'pull-requests']}),
    'kovo-official-notices-collector.yml': (
        'bac5328920be11dce6e41b7d5aff4a54aa493ff1e9168725e32e81a5d0618baf',
        {'collect': ['contents', 'pages']}),
    'kvl-quality-audit-v1.yml': (
        'ceb064dd95dc8e367e30daa4a75f5928d03fd53a922956966db64f6763aed576',
        {'sources': ['id-token'],
         'notify': ['issues']}),
    'materialize-reviewed-batches.yml': (
        'b254f1a0d25230f0d7fce23b37a801f2754855952aea9f45273d0b97d052d770',
        {'apply-reviewed': ['contents']}),
    'register-kyungil-player-master.yml': (
        'f575fefd61d7e0072492132a8f3253f7744647b9454698fe09417c9f7b1eae1b',
        {'apply-reviewed': ['contents']}),
    'register-skku-player-master.yml': (
        'df57eaf15465c99b8fdd7cb52f2bef3b83e544ee23685b04c9c3500f1a8ce597',
        {'apply-reviewed': ['contents']}),
    'vleague-auto-update-v1.yml': (
        '3bc4f43ebf75913fd67b7de5061ce8e11dc88492f3f08522d35414a3450c722d',
        {'publish': ['contents', 'id-token', 'pages'],
         'player_master_pilot': ['contents', 'id-token', 'pages'],
         'player_current_value_check': ['id-token'],
         'player_master_access_check': ['id-token'],
         'notify_failure': ['issues']}),
    'vleague-season-activation.yml': (
        'c3377610215dd536d62db5d55ac758a6f0c534fdc7ba1018cfb8108de831aac2',
        {'activate': ['contents', 'id-token', 'pages']}),
    'vleague-season-preparation.yml': (
        'e8a60a8320a38f54cd2b669237147e6833cdfc663f60652380473cc01f0fcdf9',
        {'prepare': ['issues']}),
}


class ReviewDriftTests(unittest.TestCase):
    def test_effective_grants_and_complete_writer_files(self):
        rows, result = inventory(ROOT)
        self.assertEqual({f['rule'] for f in result['findings']}, {'WORKFLOW_WRITE_REVIEW'})
        self.assertEqual({Path(f['path']).name for f in result['findings']}, set(WRITERS))
        actual = {}
        for row in rows:
            jobs = {}
            for job in row['job_permissions']:
                permissions = job['permissions']
                if permissions == 'read-all':
                    continue
                self.assertIsInstance(permissions, dict, row['path'])
                writes = sorted(k for k, v in permissions.items() if v == 'write')
                if writes:
                    jobs[job['job']] = writes
            if jobs:
                actual[Path(row['path']).name] = row['source_sha256'], jobs
        self.assertEqual(actual, WRITERS)
        self.assertEqual(sum(len(jobs) for _, jobs in actual.values()), 15)

    def test_writer_entry_conditions(self):
        # Grant snapshots alone do not explain which events may reach a writer.
        writers = {}
        for name, (_, jobs) in WRITERS.items():
            workflow = yaml.safe_load((WORKFLOWS / name).read_bytes())
            for key in jobs:
                job = workflow['jobs'][key]
                condition = job['if']
                writers[name, key] = condition
                if key == 'apply-reviewed':
                    for clause in ("github.event_name == 'workflow_dispatch'",
                                   "github.ref == 'refs/heads/fix/university-registration-2026'",
                                   "github.actor_id == '293255989'",
                                   "github.triggering_actor == github.actor",
                                   "inputs.reviewed_sha == github.sha"):
                        self.assertIn(clause, condition, name)
                elif key == 'sources':
                    for clause in ("github.event_name == 'workflow_dispatch'",
                                   'github.sha == vars.KVL_AUDIT_SOURCE_APPROVED_SHA',
                                   'github.workflow_sha == vars.KVL_AUDIT_SOURCE_APPROVED_SHA'):
                        self.assertIn(clause, condition)
                    auth, = [s for s in job['steps'] if s.get('id') == 'google-auth']
                    self.assertEqual(set(auth['with']['access_token_scopes'].split(',')), {
                        'https://www.googleapis.com/auth/drive.readonly',
                        'https://www.googleapis.com/auth/spreadsheets.readonly'})
                else:
                    self.assertIn("github.ref == 'refs/heads/main'", condition, key)
                if key in ('activate', 'sources'):
                    self.assertIn("github.triggering_actor == 'kvolleylab'", condition)
                if key in ('activate', 'player_master_access_check', 'player_current_value_check'):
                    self.assertIn("github.event_name == 'workflow_dispatch'", condition)
                if key == 'publish':
                    self.assertIn("vars.KVL_VLEAGUE_UPDATE_APPROVED == 'true'", condition)
                    self.assertIn("needs.lifecycle.outputs.allow_update == 'true'", condition)
        self.assertEqual(len(writers), 15)

    def test_notice_checkout_and_token_lifetime(self):
        data = yaml.safe_load((WORKFLOWS / 'kovo-official-notices-collector.yml').read_bytes())
        job = data['jobs']['collect']
        steps = job['steps']
        self.assertFalse(steps[0]['with']['persist-credentials'])
        for block in (data, job):
            self.assertNotIn('GH_TOKEN', block.get('env', {}))
        grants = [step for step in steps if 'github.token' in str(step)]
        push, pages = grants
        self.assertEqual(push['if'], "steps.commit.outputs.changed == 'true'")
        self.assertIn('git push origin HEAD:main', push['run'])
        self.assertIn('gh auth git-credential', push['run'])
        self.assertIn('git rev-parse HEAD', push['run'])
        self.assertIn('git remote get-url --push origin', push['run'])
        self.assertNotIn('--force', push['run'])
        self.assertIn('/pages/builds', pages['run'])
        self.assertLess(steps.index(push), steps.index(pages))

    def test_review_has_no_publish_or_schedule(self):
        data = yaml.safe_load((WORKFLOWS / 'kvl-workflow-safety-review.yml').read_bytes())
        self.assertEqual(set(data[True]), {'pull_request'})
        self.assertEqual(data['permissions'], {'contents': 'read'})
        for job in data['jobs'].values():
            self.assertNotIn('permissions', job)
            self.assertFalse(job['steps'][0]['with']['persist-credentials'])


class VLeagueCredentialBoundary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = yaml.safe_load((WORKFLOWS / 'vleague-auto-update-v1.yml').read_bytes())

    def test_only_github_steps_receive_explicit_token(self):
        self.assertNotIn('GH_TOKEN', self.workflow.get('env', {}))
        for name, expected in {
            'publish': ['kovo_vleague_ops.py preflight', 'git push origin HEAD:main', 'kovo_vleague_ops.py deploy'],
            'player_master_pilot': ['git push origin HEAD:main', 'kvl_player_master_publish.py'],
            'notify_failure': ['kovo_vleague_ops.py notify-failure'],
        }.items():
            job = self.workflow['jobs'][name]
            self.assertNotIn('GH_TOKEN', job.get('env', {}))
            checkout, = [s for s in job['steps'] if s.get('uses', '').startswith('actions/checkout@')]
            self.assertIs(checkout['with']['persist-credentials'], False)
            grants = [s for s in job['steps'] if 'github.token' in str(s)]
            self.assertEqual(len(grants), len(expected))
            for step, command in zip(grants, expected):
                self.assertIn(command, step['run'])
                self.assertEqual(step['env']['GH_TOKEN'], '${{ github.token }}')
                self.assertNotIn('KVL_GOOGLE_ACCESS_TOKEN', step['env'])

    def test_dry_run_push_requires_matching_destination_and_commit(self):
        # A shell function intercepts every git operation. No origin or token is used.
        mock = """
        git() {
          case "$*" in
            'rev-parse HEAD') echo abc ;;
            'remote get-url --push origin') echo "$MOCK_URL" ;;
            'push origin HEAD:main')
              test "$GIT_CONFIG_COUNT" = 2
              test "$GIT_CONFIG_VALUE_1" = '!gh auth git-credential'
              echo simulated ;;
            *) exit 80 ;;
          esac
        }
        """
        normal = dict(GITHUB_REPOSITORY='kvolleylab/kvolleylab', GITHUB_REF='refs/heads/main',
                      EXPECTED_SHA='abc', MOCK_URL='https://github.com/kvolleylab/kvolleylab.git')
        for name in ('publish', 'player_master_pilot'):
            steps = self.workflow['jobs'][name]['steps']
            commit, = [s for s in steps if s.get('id') == 'commit']
            push = steps[steps.index(commit) + 1]
            self.assertEqual(push['if'], "steps.commit.outputs.changed == 'true'")
            self.assertEqual(push['env']['EXPECTED_SHA'], '${{ steps.commit.outputs.sha }}')
            self.assertIn('echo "changed=true" >> "$GITHUB_OUTPUT"', commit['run'])
            self.assertIn('echo "sha=$(git rev-parse HEAD)" >> "$GITHUB_OUTPUT"', commit['run'])
            for change in ({}, {'EXPECTED_SHA': 'different'}, {'GITHUB_REF': 'refs/heads/dev'},
                           {'MOCK_URL': 'https://example.invalid/repo'}, {'GITHUB_REPOSITORY': 'other/repo'}):
                result = subprocess.run(['bash', '-c', mock + push['run']], env={**normal, **change},
                                        capture_output=True, text=True, timeout=5)
                self.assertEqual(result.returncode == 0, not change)
                self.assertEqual(result.stdout.strip(), '' if change else 'simulated')

    def test_readonly_runner_has_no_publication_or_private_inputs(self):
        data = yaml.safe_load((WORKFLOWS / 'kvl-workflow-safety-review.yml').read_bytes())
        job = data['jobs']['vleague-readonly']
        self.assertEqual(set(job), {'runs-on', 'timeout-minutes', 'steps'})
        self.assertNotIn('env', data)
        remote = [s for s in job['steps'] if 'ls-remote' in s.get('run', '')]
        self.assertEqual(len(remote), 1)
        self.assertIn('credential.helper=', remote[0]['run'])
        self.assertEqual(remote[0]['env']['GIT_TERMINAL_PROMPT'], '0')
        self.assertIn('verify_candidate_ui(', job['steps'][-1]['run'])
        self.assertIn('CandidateEnvironment', str(job))
        for step in job['steps']:
            if 'uses' in step:
                self.assertIn(step['uses'], ('actions/checkout@v4', 'actions/setup-node@v4', 'actions/setup-python@v5'))
            else:
                subprocess.run(['bash', '-n'], input=step['run'], text=True, check=True)
            for forbidden in ('github.token', 'secrets.', '--publish', 'git push', 'google-auth',
                              'GH_TOKEN', 'KVL_GOOGLE_ACCESS_TOKEN', 'continue-on-error'):
                self.assertNotIn(forbidden, str(step))
