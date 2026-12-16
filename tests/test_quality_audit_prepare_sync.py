"""Synthetic provider responses only. Never supply credentials in PR tests."""
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from scripts.quality_audit import prepare_sync_v2 as prep, sync_provenance_v2 as sync

ROOT = Path(__file__).resolve().parents[1]


class DeploymentPreparation(unittest.TestCase):
    def setUp(self):
        self.sha = prep.git(ROOT, 'rev-parse', 'HEAD').decode().strip()
        self.rows, _ = prep.snapshots(ROOT, self.sha)
        self.mapping = {k: {'id': 'private-id-' + k} for k in prep.ALIASES}
        self.meta = {'version': '21', 'modifiedTime': '2026-01-01T00:00:00Z', 'id': 'private-id'}
        self.enterContext(patch.dict(os.environ, {
            'KVL_AUDIT_DRIVE_MAP': json.dumps(self.mapping),
            'KVL_GOOGLE_ACCESS_TOKEN': 'dummy-secret'}, clear=True))
        self.metadata = self.enterContext(patch.object(prep, 'file_metadata', return_value=self.meta))
        self.enterContext(patch.object(prep.sources, '_drive_input',
                                       side_effect=lambda k, mapping: {'values': self.rows[k]}))
        self.enterContext(patch.object(prep.sources, 'master_rows', side_effect=lambda x: x))

    def test_existing_consumer_accepts_matching_independent_build(self):
        doc = prep.prepare(ROOT, self.sha)
        raw = json.dumps(doc).encode()
        self.assertEqual(self.metadata.call_count, 4)
        self.assertNotIn(b'private-id', raw)
        self.assertNotIn(b'dummy-secret', raw)
        public = {path: (ROOT / path).read_bytes() for path in sync.PATHS}
        build = dict(url=sync.BUILD_URL.replace('latest', '321'), status='built',
                     commit=self.sha, error={'message': None}, created_at=prep.now(), updated_at=prep.now())
        result = sync.verify_sync(ROOT, self.sha, raw, build, dict.fromkeys(prep.ALIASES, self.meta), public)
        self.assertEqual(result['export_count'], 4)
        build['created_at'] = '2026-01-01T00:00:00Z'
        with self.assertRaisesRegex(ValueError, 'DEPLOYMENT_TIME_ORDER'):
            sync.verify_sync(ROOT, self.sha, raw, build, dict.fromkeys(prep.ALIASES, self.meta), public)

    def test_uncommitted_export_stops_before_metadata(self):
        with patch.object(Path, 'read_bytes', return_value=b'{}'), self.assertRaisesRegex(
                ValueError, 'EXPORT_WORKTREE_MISMATCH'):
            prep.prepare(ROOT, self.sha)
        self.metadata.assert_not_called()

    def test_revision_changes_during_read(self):
        self.metadata.side_effect = [self.meta]*3 + [dict(self.meta, version='22')]
        with self.assertRaisesRegex(ValueError, 'SOURCE_CHANGED_DURING_READ'):
            prep.prepare(ROOT, self.sha)

    def test_mismatch_and_duplicates(self):
        self.rows['cup'][0]['date'] = '2000-01-01'
        with self.assertRaisesRegex(ValueError, 'SOURCE_MISMATCH'):
            prep.prepare(ROOT, self.sha)
        self.rows['cup'][0] = self.rows['cup'][1]
        with self.assertRaisesRegex(ValueError, 'SOURCE_MISMATCH'):
            prep.prepare(ROOT, self.sha)
        self.rows['cup'].pop()
        with self.assertRaisesRegex(ValueError, 'SOURCE_COUNT'):
            prep.prepare(ROOT, self.sha)

    def test_wrong_commit_or_missing_source_stops_before_metadata(self):
        with self.assertRaisesRegex(ValueError, 'BASE_SHA'):
            prep.prepare(ROOT, '0'*40)
        with patch.dict(os.environ, {}, clear=True), self.assertRaisesRegex(ValueError, 'SOURCE_BINDINGS_MISSING'):
            prep.prepare(ROOT, self.sha)
        self.metadata.assert_not_called()

    def test_detached_diagnostic_with_existing_vleague_writer(self):
        from scripts.quality_audit import pages_receipt_v2 as link
        import sys
        with patch.object(sys, 'path', [str(ROOT / 'scripts'), *sys.path]):
            import kovo_vleague_ops as ops
        raw = json.dumps(prep.prepare(ROOT, self.sha)).encode()
        build = dict(url=sync.BUILD_URL.replace('latest', '321'), status='built',
                     commit=self.sha, error={'message': None}, created_at=prep.now(), updated_at=prep.now())
        report = ops.deployment_receipt(ROOT, ops.expected_data(ROOT), self.sha, True)
        latest = self.enterContext(patch.object(sync, 'github_build', return_value=build))
        self.enterContext(patch.object(link, 'file_metadata', self.metadata))
        public = {sync.ORIGIN + path: (ROOT / path).read_bytes() for path in sync.PATHS}
        self.enterContext(patch.object(sync, 'public_bytes', side_effect=public.__getitem__))

        def run(**changes):
            return link.verify_pair(ROOT, self.sha, raw, json.dumps(dict(report, **changes)).encode())

        result = run()
        self.assertTrue(result['diagnostic_only'])
        self.assertEqual(result['export_count'], 4)
        self.assertEqual(result['pages_build_id'], 321)
        self.assertNotIn('status', result)
        for field, value in [('built_sha', '0'*40), ('expected_sha', '0'*40), ('verified_files', []),
                             ('verified_file_sha256', {}), ('verified_payload_sha256', {}),
                             ('status', 'FAILED'), ('verified_at', '2026-01-01T00:00:00Z')]:
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'RECEIPT_'):
                run(**{field: value})
        latest.side_effect = [build, dict(build, url=sync.BUILD_URL.replace('latest', '322'))]
        with self.assertRaisesRegex(ValueError, 'BUILD_CHANGED_DURING_READ'):
            run()
        latest.side_effect = None
        self.metadata.side_effect = [self.meta]*3 + [dict(self.meta, version='22')]
        with self.assertRaisesRegex(ValueError, 'SOURCE_CHANGED_DURING_READ'):
            run()
        self.metadata.side_effect = None
        public[next(url for url in public if '/kovo-cup-' in url)] += b' '
        with self.assertRaisesRegex(ValueError, 'EXPORT_CONTENT_MISMATCH'):
            run()
