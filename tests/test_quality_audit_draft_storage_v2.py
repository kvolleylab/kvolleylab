"""Release boundary for a read-only draft observation. All IDs below are synthetic."""
import hashlib
import json
from pathlib import Path
from subprocess import CompletedProcess, TimeoutExpired
import tempfile
import unittest
from unittest.mock import patch

from scripts.quality_audit import draft_storage_v2 as d
from scripts.quality_audit import stages_v2


class DraftStorageTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.change = dict(division='W', before=2, after=3, commit='a'*40, oldBlob='b'*40,
                           blob='c'*40, model='d'*64)
        self.result = dict(status='NEEDS_UI', **self.change)
        self.record = self.root / d.REVIEW_RECORD
        self.record.parent.mkdir(parents=True)
        self.record.write_text(json.dumps(dict(change=self.change, ui_sha256='1'*64, public_sha256='2'*64,
                                               review='INDEPENDENT_AUTHENTICATED_SAVE_AND_LIVE_READBACK')))
        self.digest = hashlib.sha256(self.record.read_bytes()).hexdigest()

    def inspect(self, result, live=True):
        output = CompletedProcess([], 0, json.dumps(result).encode())
        with patch.object(d.subprocess, 'run', return_value=output) as command:
            row = d.draft_storage_check(self.root, live=live)
            if live:
                self.assertEqual(set(command.call_args.kwargs['env']), {'PATH'})
            else:
                command.assert_not_called()
            return row

    def test_git_or_candidate_file_does_not_authorize_itself(self):
        self.assertEqual(self.inspect(self.result, live=False)['outcome'], 'NOT RUN')
        self.assertEqual(self.inspect({'status':'WAITING'})['outcome'], 'NOT RUN')
        self.assertEqual(self.inspect(self.result)['outcome'], 'NOT VERIFIED')
        for bad in [dict(status='PASS'), dict(self.result, extra='private-example'),
                    dict(self.result, before=True), dict(self.result, commit=None), {}]:
            row = self.inspect(bad)
            self.assertFalse(row['complete'])
            self.assertNotIn('private-example', str(row))

    def test_missing_checkout_and_process_errors_hold(self):
        with patch.object(d.subprocess, 'run', side_effect=TimeoutExpired('node', 35)):
            self.assertEqual(d.draft_storage_check(self.root, live=True)['outcome'], 'NOT VERIFIED')

    def test_review_cannot_follow_a_new_change_or_edited_record(self):
        with patch.object(d, 'REVIEWED_OBSERVATION_SHA256', self.digest):
            self.assertEqual(self.inspect(self.result)['outcome'], 'PASS')
            for key, value in [('commit','0'*40),('blob','1'*40),('model','2'*64),('division','M')]:
                self.assertEqual(self.inspect(dict(self.result, **{key:value}))['outcome'], 'NOT VERIFIED')
            self.record.write_bytes(self.record.read_bytes()+b' ')
            self.assertEqual(self.inspect(self.result)['outcome'], 'NOT VERIFIED')

    def test_required_stage_still_uses_original_ids_and_separate_checks(self):
        results = []
        def sample(*a, **kw):
            return d.check('synthetic', 'NOT VERIFIED')
        with patch.object(stages_v2, 'roster_source_check', sample), \
             patch.object(stages_v2, 'sync_timestamp_check', sample), \
             patch.object(d.subprocess, 'run', return_value=CompletedProcess([],0,json.dumps(self.result).encode())):
            stages_v2.execute_stage(self.root, dict(kind='limitations'), results.append, 'a'*40, live=True)
        self.assertEqual([r['id'] for r in results].count(d.SCOPE), 1)
        self.assertEqual(next(r for r in results if r['id']==d.SCOPE)['outcome'], 'NOT VERIFIED')
        self.assertEqual(next(r for r in results if r['id']=='security:release-enforcement')['outcome'],
                         'NOT VERIFIED')
