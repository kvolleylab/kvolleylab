"""Exercise embedded workflow guards without credentials, network or git writes."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
ACTIVATION = ROOT / '.github/workflows/vleague-season-activation.yml'
PREPARATION = ROOT / '.github/workflows/vleague-season-preparation.yml'


def embedded_python(name):
    step = ACTIVATION.read_text().split('      - name: ' + name + '\n', 1)[1]
    step = step.split('\n      - name:', 1)[0]
    block = step.split("          python - <<'PY'\n", 1)[1].split('\n          PY', 1)[0]
    return '\n'.join(line[10:] if line.startswith(' ' * 10) else line for line in block.splitlines())


def preparation_notification_script():
    block = PREPARATION.read_text().split('          script: |\n', 1)[1]
    return '\n'.join(line[12:] if line.startswith(' ' * 12) else line
                     for line in block.splitlines())


def run_preparation_notification(*, runs=(), comments=(), run_id=500, run_number=10,
                                 season='2026-27'):
    """Execute the real workflow JavaScript with in-memory GitHub responses."""
    harness = r'''
      const fs = require('node:fs');
      const input = JSON.parse(fs.readFileSync(0, 'utf8'));
      const requests = [], created = [];
      const listRuns = () => {}, listComments = () => {};
      const github = {rest:{
        actions:{listWorkflowRuns:listRuns},
        issues:{listComments,createComment:async args => {created.push(args);return {data:{id:1}};}}
      },paginate:async(method,args)=>{
        requests.push({kind:method===listRuns?'runs':'comments',args});
        if(method===listRuns)return input.runs;
        if(method===listComments)return input.comments;
        throw Error('UNEXPECTED_GITHUB_METHOD');
      }};
      const context = {repo:{owner:'kvolleylab',repo:'kvolleylab'},
        ref:'refs/heads/main',runId:input.run_id,runNumber:input.run_number};
      const invoke = new Function('github','context','process',
        'return (async()=>{'+input.script+'})()');
      invoke(github,context,{env:{CURRENT_SEASON:input.season}})
        .then(()=>process.stdout.write(JSON.stringify({requests,created})))
        .catch(e=>{process.stderr.write(e.message);process.exitCode=1;});
    '''
    payload = {'script': preparation_notification_script(), 'runs': list(runs),
               'comments': list(comments), 'run_id': run_id,
               'run_number': run_number, 'season': season}
    result = subprocess.run(['node', '-e', harness], input=json.dumps(payload),
                            text=True, capture_output=True, check=True)
    return json.loads(result.stdout)


def successful_preparation(run_id=400, run_number=8, **changes):
    return {'id': run_id, 'run_number': run_number, 'head_branch': 'main',
            'status': 'completed', 'conclusion': 'success', 'event': 'schedule',
            'updated_at': '2027-01-11T01:00:00Z', **changes}


def bot_comment(body, created_at='2027-01-04T01:00:00Z', login='github-actions[bot]'):
    return {'body': body, 'created_at': created_at, 'user': {'login': login}}


class SeasonWorkflowGuards(unittest.TestCase):
    def test_unsafe_dispatch_inputs_fail_before_commands(self):
        script = embedded_python('Validate bounded proposal arguments before any authentication')
        valid = {'PROPOSAL_PATH': 'data/automation/season-proposals/2027-28',
                 'APPROVED_PACKAGE_SHA256': 'a' * 64}
        for field, bad in [('PROPOSAL_PATH', '../../data/master'),
                           ('PROPOSAL_PATH', 'data/automation/season-proposals/2027-28; echo BAD'),
                           ('APPROVED_PACKAGE_SHA256', '$(echo BAD)'),
                           ('APPROVED_PACKAGE_SHA256', 'a' * 63)]:
            with self.subTest(field=field, value=bad), patch.dict(os.environ, {**valid, field: bad}):
                with self.assertRaises(SystemExit):
                    exec(compile(script, str(ACTIVATION), 'exec'), {})
        with patch.dict(os.environ, valid):
            exec(compile(script, str(ACTIVATION), 'exec'), {})

    def guard(self, *, receipt_extra=None, receipt_missing=False, dirty_extra=None,
              staged_extra=None, remote_changed=False):
        season = '2027-28'
        paths = {g: f'data/competitions/v-league-{g}-{season}/data.json' for g in ('men', 'women')}
        expected = set(paths.values()) | {p.replace('/data.json', '/config.json') for p in paths.values()} | {
            f'data/kovo/vleague/{season}/state_v1.json',
            f'config/automation/vleague-{season}_v1.json',
            f'config/automation/vleague-{season}-runtime_v1.json',
            f'data/automation/approvals/vleague-{season}.json',
            'config/automation/vleague-active.json', 'config/automation/vleague-active-public.json'}
        context = SimpleNamespace(legacy=False, season=season, data_paths=paths,
            state_path=f'data/kovo/vleague/{season}/state_v1.json',
            policy_path=f'config/automation/vleague-{season}_v1.json')
        runtime = ModuleType('kvl_vleague_runtime'); runtime.load_runtime = lambda _: context
        receipt = sorted(expected)
        if receipt_extra: receipt.append(receipt_extra)
        if receipt_missing: receipt.pop()
        dirty = expected | ({dirty_extra} if dirty_extra else set())
        calls = []
        def output(args, **kwargs):
            if args[:2] == ['gh', 'api']:
                return ('b' if remote_changed else 'a') * 40
            if args[1:] == ['rev-parse', 'HEAD']: return 'a' * 40
            if args[1:] == ['diff', '--name-only']: return '\n'.join(sorted(dirty))
            if args[1:] == ['ls-files', '--others', '--exclude-standard']: return ''
            if args[1:] == ['diff', '--cached', '--name-only']:
                # Before staging there is no previous index; afterward, expose
                # the controlled staged set to exercise the second guard.
                staged = expected if any(c[:2] == ['git', 'add'] for c in calls) else set()
                return '\n'.join(sorted(staged | ({staged_extra} if staged_extra else set())))
            raise AssertionError(args)
        with tempfile.TemporaryDirectory() as temporary, ExitStack() as stack:
            location = Path(temporary) / 'kvl-season-activation/activate'
            location.mkdir(parents=True)
            (location / 'receipt.json').write_text(json.dumps({'changed_files': receipt}))
            stack.enter_context(patch.dict(os.environ, {'RUNNER_TEMP': temporary}))
            stack.enter_context(patch.dict(sys.modules, {'kvl_vleague_runtime': runtime}))
            stack.enter_context(patch.object(sys, 'path', sys.path.copy()))
            stack.enter_context(patch('subprocess.check_output', side_effect=output))
            stack.enter_context(patch('subprocess.run', side_effect=lambda args, **_: calls.append(args)))
            try:
                exec(compile(embedded_python('Commit only the exact new-season activation allowlist'),
                             str(ACTIVATION), 'exec'), {})
                error = None
            except SystemExit as exc:
                error = str(exc)
        return error, calls

    def test_only_exact_new_season_files_can_be_committed(self):
        error, calls = self.guard()
        self.assertIsNone(error)
        self.assertEqual(sum(c[:2] == ['git', 'push'] for c in calls), 1)
        self.assertFalse(any('data/master' in arg for c in calls for arg in c))

    def test_forged_or_incomplete_receipt_cannot_stage_or_push(self):
        for arguments in ({'receipt_extra': 'data/master/player_master_229_v2.json'},
                          {'receipt_missing': True}):
            error, calls = self.guard(**arguments)
            self.assertEqual(error, 'ACTIVATION_OUTPUT_ALLOWLIST_MISMATCH')
            self.assertFalse(calls)

    def test_protected_dirty_file_cannot_be_committed(self):
        error, calls = self.guard(dirty_extra='data/competitions/v-league-men-2026-27/data.json')
        self.assertEqual(error, 'UNEXPECTED_ACTIVATION_FILE_CHANGE')
        self.assertFalse(calls)

    def test_existing_unrelated_staged_file_cannot_be_committed(self):
        error, calls = self.guard(staged_extra='data/master/player_master_229_v2.json')
        self.assertEqual(error, 'UNEXPECTED_ACTIVATION_FILE_CHANGE')
        self.assertFalse(calls)

    def test_concurrent_main_change_stops_before_commit(self):
        error, calls = self.guard(remote_changed=True)
        self.assertEqual(error, 'MAIN_HEAD_CHANGED')
        self.assertFalse(calls)

    def test_google_auth_follows_preflight_and_requires_owner_dispatch(self):
        workflow = ACTIVATION.read_text()
        self.assertLess(workflow.index('scripts/kvl_season_activate.py check'),
                        workflow.index('uses: google-github-actions/auth@'))
        self.assertIn("github.actor == 'kvolleylab' && github.triggering_actor == 'kvolleylab'", workflow)
        self.assertIn('group: kvl-vleague-${{ github.ref }}', workflow)
        self.assertNotIn('schedule:', workflow)
        self.assertNotIn('${{ inputs.', '\n'.join(line for line in workflow.splitlines() if 'run:' in line))

    def test_discovery_has_no_google_or_git_write_steps(self):
        workflow = PREPARATION.read_text()
        for forbidden in ('google-github-actions/auth', 'contents: write', 'git push', 'KVL_GOOGLE_ACCESS_TOKEN'):
            self.assertNotIn(forbidden, workflow)
        self.assertIn('if: failure() && !cancelled()', workflow)
        self.assertIn('github.paginate(github.rest.issues.listComments', workflow)
        self.assertLess(workflow.index('comments.some('), workflow.index('issues.createComment('))
        self.assertIn('actions: read', workflow)

    def test_first_unrecovered_preparation_failure_opens_one_incident(self):
        first = run_preparation_notification()
        self.assertEqual(len(first['created']), 1)
        body = first['created'][0]['body']
        self.assertIn('failure-v2:2026-27:after-initial', body)
        repeated = run_preparation_notification(comments=[bot_comment(body)], run_id=501,
                                                 run_number=11)
        self.assertFalse(repeated['created'])

    def test_successful_main_preparation_allows_a_new_failure_alert(self):
        old = bot_comment('<!-- kvl-season-preparation-failure-v2:2026-27:after-initial -->')
        result = run_preparation_notification(runs=[successful_preparation()], comments=[old])
        self.assertEqual(len(result['created']), 1)
        self.assertIn('failure-v2:2026-27:after-400', result['created'][0]['body'])
        repeated = run_preparation_notification(runs=[successful_preparation()],
            comments=[old, bot_comment(result['created'][0]['body'])], run_id=501, run_number=11)
        self.assertFalse(repeated['created'])

    def test_pr_validation_failed_cancelled_and_newer_runs_are_not_recovery(self):
        old = bot_comment('<!-- kvl-season-preparation-failure-v2:2026-27:after-initial -->')
        runs = [successful_preparation(event='pull_request'),
                successful_preparation(head_branch='feature/test'),
                successful_preparation(conclusion='failure'),
                successful_preparation(conclusion='cancelled'),
                successful_preparation(status='in_progress'),
                successful_preparation(run_id=600, run_number=11),
                successful_preparation(run_id=500, run_number=9)]
        self.assertFalse(run_preparation_notification(runs=runs, comments=[old])['created'])

    def test_latest_successful_manual_preparation_is_a_recovery_boundary(self):
        runs = [successful_preparation(), successful_preparation(run_id=450, run_number=9,
                                                                  event='workflow_dispatch')]
        result = run_preparation_notification(runs=runs)
        self.assertIn('after-450', result['created'][0]['body'])
        query = result['requests'][0]
        self.assertEqual(query['kind'], 'runs')
        self.assertEqual(query['args']['workflow_id'], 'vleague-season-preparation.yml')
        self.assertEqual(query['args']['branch'], 'main')
        self.assertEqual(query['args']['status'], 'success')

    def test_existing_v1_incident_deduplicates_until_later_success(self):
        old = bot_comment('<!-- kvl-season-preparation-failure-v1:2026-27 -->')
        self.assertFalse(run_preparation_notification(comments=[old])['created'])
        earlier_success = successful_preparation(updated_at='2026-12-28T01:00:00Z')
        self.assertFalse(run_preparation_notification(runs=[earlier_success], comments=[old])['created'])
        result = run_preparation_notification(runs=[successful_preparation()], comments=[old])
        self.assertEqual(len(result['created']), 1)

    def test_comment_from_another_user_cannot_suppress_preparation_failure(self):
        forged = bot_comment('<!-- kvl-season-preparation-failure-v2:2026-27:after-initial -->',
                             login='someone')
        self.assertEqual(len(run_preparation_notification(comments=[forged])['created']), 1)


if __name__ == '__main__':
    unittest.main()
