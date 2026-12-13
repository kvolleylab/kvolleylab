"""Verify archival bytes, and reject executable copies of the retired jobs."""
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / '.github/archived-workflows/2026-07-13'
CHECKSUM = '6f9a23d6da81b1f95259588be20640838527c6718738dcc8cfc345722298e8db'


def instructions(workflow):
    for job in workflow['jobs'].values():
        steps = [s['run'].strip() for s in job.get('steps', []) if 'run' in s]
        if steps:
            yield sha256(json.dumps(steps).encode()).digest()


def baseline(archive):
    manifest = (archive / 'SHA256SUMS').read_bytes()
    if sha256(manifest).hexdigest() != CHECKSUM:
        raise ValueError('Unreviewed historical inventory')
    result = {}
    for line in manifest.decode().splitlines():
        digest, name = line.split('  ')
        path = archive / name
        original = name.removesuffix('.txt')
        if path.is_symlink() or sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError('Archive changed')
        result[original] = yaml.safe_load(path.read_bytes())
    return result


def verify_active(active, archived):
    retired = {key for job in archived.values() for key in instructions(job)}
    for f in active.iterdir():
        if f.suffix.lower() not in ('.yaml', '.yml'):
            continue
        if f.name in archived:
            raise ValueError('Retired filename reactivated')
        raw = f.read_text(encoding='utf-8')
        if 'archived-workflows/2026-07-13' in raw:
            raise ValueError('Archived definition referenced by active workflow')
        workflow = yaml.safe_load(raw)
        if retired.intersection(instructions(workflow)):
            raise ValueError('Retired commands reinstalled')
        triggers = workflow.get('on', workflow.get(True))
        if triggers == {'push': {'branches': ['main'], 'paths': ['.github/workflows/' + f.name]}}:
            for job in workflow['jobs'].values():
                perms = job.get('permissions', workflow.get('permissions'))
                if perms is None or perms == 'write-all' or isinstance(perms, dict) and perms.get('contents') == 'write':
                    raise ValueError('Self-triggered main writer')


class RetiredWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = baseline(ARCHIVE)

    def test_preserved_legacy_scope(self):
        self.assertEqual(len(self.old), 27)
        self.assertEqual({p.name for p in ARCHIVE.iterdir()},
                         {'SHA256SUMS'} | {name+'.txt' for name in self.old})
        for name, data in self.old.items():
            self.assertEqual(data.get('on', data.get(True)),
                             {'push': {'branches': ['main'], 'paths': ['.github/workflows/'+name]}})
            self.assertEqual(data['permissions'], {'contents':'write'})
            self.assertIn('git push', (ARCHIVE/(name+'.txt')).read_text())

    def test_no_active_copy(self):
        verify_active(ROOT / '.github/workflows', self.old)

    def test_copy_or_renamed_job_fails_even_if_trigger_changed(self):
        name = next(iter(self.old))
        with tempfile.TemporaryDirectory() as folder:
            active = Path(folder)
            path = active / name
            path.write_text('name: retired')
            with self.assertRaisesRegex(ValueError, 'filename'):
                verify_active(active, self.old)
            path.unlink()
            copy = (ARCHIVE / (name+'.txt')).read_text().replace(name, 'renamed.yml').replace('main', 'other', 1)
            (active / 'renamed.yml').write_text(copy)
            with self.assertRaisesRegex(ValueError, 'reinstalled'):
                verify_active(active, self.old)

    def test_new_self_writing_job_blocked_read_only_allowed(self):
        with tempfile.TemporaryDirectory() as folder:
            active = Path(folder)
            job = active / 'new.yml'
            config = """on:
  push:
    branches: [main]
    paths: [.github/workflows/new.yml]
jobs:
  action:
    permissions:
      contents: write
    steps:
      - run: echo isolated
"""
            job.write_text(config)
            with self.assertRaisesRegex(ValueError, 'Self-triggered'):
                verify_active(active, self.old)
            job.write_text(config.replace('contents: write','contents: read'))
            verify_active(active, self.old)

    def test_changed_manifest_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder)
            (archive / 'SHA256SUMS').write_bytes((ARCHIVE / 'SHA256SUMS').read_bytes()+b' ')
            with self.assertRaisesRegex(ValueError,'inventory'):
                baseline(archive)


class IndexWriterTests(unittest.TestCase):
    """Exercise the exact final workflow script against a temporary local bare repository."""
    outputs = ['data/international/country-directory-v1.json',
               'data/international/country-roster-index-v1.json']
    proposal = 'refs/heads/automation/international-country-index-v1'

    def git(self, *args):
        return self.run_process('git', *args).stdout.strip()

    def run_process(self, *args, check=True):
        import subprocess
        return subprocess.run(args, cwd=self.local, env=self.env, capture_output=True,
                              text=True, check=check, timeout=15)

    def setUp(self):
        import os
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.local = Path(tmp.name)
        self.env = {'HOME':tmp.name, 'PATH':tmp.name+os.pathsep+os.environ['PATH'],
                    'GIT_CONFIG_NOSYSTEM':'1', 'GIT_ALLOW_PROTOCOL':'file',
                    'GITHUB_REPOSITORY':'kvolleylab/kvolleylab','GITHUB_REF':'refs/heads/main'}
        self.workflow = yaml.safe_load((ROOT / '.github/workflows/international-country-index-review-v1.yml').read_bytes())
        self.job = self.workflow['jobs']['derive-and-propose']
        self.cmd = self.job['steps'][-1]['run']
        stub = self.local / 'gh'
        stub.write_text('#!/bin/sh\necho "$*" >> calls\nif [ "$2" = list ]; then echo 0; fi\n')
        stub.chmod(0o700)
        self.git('init','-q','-b','main')
        self.git('config','user.name','Fixture')
        self.git('config','user.email','fixture@example.invalid')
        self.git('init','-q','--bare','remote.git')
        self.git('remote','add','origin',str(self.local/'remote.git'))
        for name in self.outputs+['protected.json']:
            path = self.local/name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text('{}')
        self.git('add','--',*self.outputs,'protected.json')
        self.git('commit','-qm','baseline')
        self.git('push','-q','origin','main')
        self.env['GITHUB_SHA'] = self.git('rev-parse','HEAD')

    def test_normal_proposal_updates_only_review_branch(self):
        self.assertEqual(self.workflow['permissions'], {'contents':'read'})
        self.assertIn("github.ref == 'refs/heads/main'", self.job['if'])
        self.assertFalse(self.job['steps'][0]['with']['persist-credentials'])
        (self.local/self.outputs[0]).write_text('{"test":1}')
        self.run_process('bash','-c',self.cmd)
        self.assertEqual(self.git('--git-dir=remote.git','rev-parse','refs/heads/main'),self.env['GITHUB_SHA'])
        self.assertEqual(self.git('--git-dir=remote.git','diff','--name-only','refs/heads/main',self.proposal),
                         self.outputs[0])
        self.assertIn('pr create --base main --head automation/international-country-index-v1',
                      (self.local/'calls').read_text())

    def test_no_change_no_request(self):
        self.run_process('bash','-c',self.cmd)
        self.assertFalse((self.local/'calls').exists())
        self.assertFalse(self.git('ls-remote','origin',self.proposal))

    def assert_blocked(self):
        self.assertNotEqual(self.run_process('bash','-c',self.cmd,check=False).returncode,0)
        self.assertFalse(self.git('ls-remote','origin',self.proposal))
        self.assertFalse((self.local/'calls').exists())

    def test_wrong_ref_or_extra_staged_file(self):
        (self.local/self.outputs[1]).write_text('[]')
        self.env['GITHUB_REF']='refs/heads/dev'
        self.assert_blocked()
        self.env['GITHUB_REF']='refs/heads/main'
        (self.local/'protected.json').write_text('[]')
        self.git('add','protected.json')
        self.assert_blocked()

    def test_changed_remote_base(self):
        self.git('commit','--allow-empty','-qm','new base')
        self.git('push','-q','origin','main')
        self.git('switch','--detach',self.env['GITHUB_SHA'])
        (self.local/self.outputs[0]).write_text('[]')
        self.assert_blocked()

    def test_symlink_is_not_an_index(self):
        target=self.local/self.outputs[0]
        target.unlink()
        target.symlink_to(self.local/'protected.json')
        self.assert_blocked()
