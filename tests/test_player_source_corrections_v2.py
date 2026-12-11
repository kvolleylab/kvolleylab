"""Owner-scoped source correction acceptance; all mutation tests use temp Git roots."""
import base64
from copy import deepcopy
import gzip
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import apply_player_corrections_v2 as migration
import apply_school_corrections_v1 as school


class ApprovedPlayerSourceCorrectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = json.loads((ROOT / migration.REGISTRY).read_text())
        cls.original_reader = migration.baseline_bytes
        cls.baseline = {p: cls.original_reader(ROOT, p) for p in
                        {*migration.EDITABLE, *cls.registry['original_files'], migration.REGISTRY}}

    def fixture(self, original=False):
        temporary = tempfile.TemporaryDirectory(prefix='kvl-approved-player-')
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        paths = {migration.RETURN_INDEX, *migration.EDITABLE, *self.registry['original_files'], migration.REGISTRY,
                 'data/master/school_v2/meta.json'}
        paths.update(json.loads((ROOT / 'data/master/school_v2/meta.json').read_text())['files'])
        for path in paths:
            target = root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            raw = self.baseline[path] if original and path in migration.EDITABLE else (ROOT / path).read_bytes()
            target.write_bytes(raw)
        subprocess.run(['git', 'init', '-q'], cwd=root, check=True)
        subprocess.run(['git', 'add', 'data'], cwd=root, check=True)
        self.addCleanup(patch.stopall)
        patch.object(migration, 'baseline_bytes', side_effect=lambda _root, path: self.baseline[path]).start()
        return root

    @staticmethod
    def hashes(root):
        return {p: migration.sha256((root / p).read_bytes()) for p in migration.EDITABLE}

    def test_current_branch_has_exact_approved_changes_and_no_production_authority(self):
        registry = migration.verify_sources(ROOT)
        self.assertEqual(registry['branch_source_approval']['scope'], 'isolated_git_branch_only')
        self.assertFalse(registry['branch_source_approval']['drive_write_authorized'])
        self.assertFalse(registry['branch_source_approval']['member_write_authorized'])
        self.assertFalse(registry['branch_source_approval']['production_authorized'])

    def test_apply_is_exact_and_second_apply_changes_no_bytes(self):
        root = self.fixture(original=True)
        self.assertEqual(migration.apply(root), list(migration.EDITABLE))
        first = self.hashes(root)
        self.assertEqual(migration.apply(root), [])
        self.assertEqual(self.hashes(root), first)
        rows = json.loads((root / migration.PRO).read_text())
        for old in ('KVL-P-001635', 'KVL-P-001646'):
            self.assertEqual(next(p for p in rows if p['system'].get('legacy_player_id') == old)['identity']['birth_date'], '')

    def test_interrupted_file_boundary_can_resume_but_cannot_pass_before_completion(self):
        root = self.fixture(original=True)
        (root / migration.PRO).write_bytes((ROOT / migration.PRO).read_bytes())
        with self.assertRaisesRegex(ValueError, 'CORRECTED_SOURCE_CHANGED'):
            migration.verify_sources(root)
        self.assertEqual(len(migration.apply(root)), 3)
        migration.verify_sources(root, historical=True)
        with self.assertRaisesRegex(ValueError, 'CORRECTED_SOURCE_CHANGED'):
            migration.verify_sources(root)

    def test_current_return_snapshot_is_idempotent_and_rejects_changed_notice_or_player(self):
        root = self.fixture()
        self.assertEqual(migration.apply(root), [])
        source = root / migration.RETURN_INDEX
        original = source.read_bytes()
        index = json.loads(original)
        next(n for n in index['notices'] if n['id'] == 159741)['html_sha256'] = '0' * 64
        source.write_bytes(migration.encoded(index))
        with self.assertRaisesRegex(ValueError, 'RETURN_NOTICE_CHANGED'):
            migration.verify_sources(root)
        source.write_bytes(original)
        path = root / migration.ROSTER
        roster = json.loads(path.read_bytes())
        next(p for p in roster['HDC']['players'] if p['name'] == '오은렬')['playerId'] = 'invented'
        path.write_bytes(migration.encoded(roster))
        before = self.hashes(root)
        with self.assertRaisesRegex(ValueError, 'CORRECTED_SOURCE_CHANGED'):
            migration.apply(root)
        self.assertEqual(self.hashes(root), before)

    def test_source_drift_blocks_every_write_before_application(self):
        root = self.fixture(original=True)
        path = root / migration.UNIVERSITY
        rows = json.loads(path.read_text())
        rows[0]['identity']['birth_date'] = '2000-01-01'
        path.write_bytes(migration.encoded(rows))
        before = self.hashes(root)
        with self.assertRaisesRegex(ValueError, 'APPLY_SOURCE_DRIFT'):
            migration.apply(root)
        self.assertEqual(self.hashes(root), before)

    def test_changed_approval_or_mapping_cannot_be_accepted_by_refreshing_hashes(self):
        for change, code in [
            (lambda r: r['id_corrections'][0].update(new_id='KVL-P-999999'), 'APPROVED_MAPPING_CHANGED'),
            (lambda r: r['name_corrections'][0].update(after='different'), 'APPROVED_MAPPING_CHANGED'),
            (lambda r: r['branch_source_approval'].update(production_authorized=True), 'APPROVAL_SCOPE'),
        ]:
            with self.subTest(code=code):
                registry = deepcopy(self.registry)
                change(registry)
                with self.assertRaisesRegex(ValueError, code):
                    migration.expected_sources(ROOT, registry)

    def test_corrupted_postimage_digest_fails_closed(self):
        registry = deepcopy(self.registry)
        registry['id_corrections'][0]['corrected_row_sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'CORRECTED_ROW_DIGEST'):
            migration.expected_sources(ROOT, registry)

    def test_reserved_id_in_another_tracked_source_blocks_before_writes(self):
        root = self.fixture(original=True)
        extra = root / 'data/another-registry.json'
        extra.write_text('{"player_id":"KVL-P-001817"}')
        subprocess.run(['git', 'add', 'data/another-registry.json'], cwd=root, check=True)
        before = self.hashes(root)
        with self.assertRaisesRegex(ValueError, 'ID_USED_ELSEWHERE'):
            migration.apply(root)
        self.assertEqual(self.hashes(root), before)

    def test_collision_hidden_in_compressed_school_registry_is_detected(self):
        root = self.fixture()
        metadata = root / 'data/master/school_v2/meta.json'
        meta = json.loads(metadata.read_text())
        payload = ''.join((root / name).read_text() for name in meta['files'])
        rows = json.loads(gzip.decompress(base64.b64decode(payload)))
        rows[0][0] = 'KVL-P-001817'
        first = meta['files'][0]
        (root / first).write_text(base64.b64encode(gzip.compress(json.dumps(rows).encode())).decode())
        meta['files'] = [first]
        metadata.write_text(json.dumps(meta))
        with self.assertRaisesRegex(ValueError, 'ID_USED_ELSEWHERE'):
            migration.verify_sources(root)

    def test_protected_national_identity_source_cannot_change(self):
        root = self.fixture(original=True)
        protected = root / 'data/national/player_id_links_v1.json'
        protected.write_bytes(protected.read_bytes() + b' ')
        before = self.hashes(root)
        with self.assertRaisesRegex(ValueError, 'PROTECTED_SOURCE_CHANGED'):
            migration.apply(root)
        self.assertEqual(self.hashes(root), before)

    def test_forged_legacy_metadata_and_unrelated_field_change_are_rejected(self):
        root = self.fixture()
        path = root / migration.PRO
        rows = json.loads(path.read_text())
        target = next(p for p in rows if p['system']['player_id'] == 'KVL-P-001817')
        target['system']['legacy_player_id'] = 'KVL-P-001621'
        target['identity']['birth_date'] = '2000-01-01'
        path.write_bytes(migration.encoded(rows))
        with self.assertRaisesRegex(ValueError, 'CORRECTED_SOURCE_CHANGED'):
            migration.verify_sources(root)


class ConfirmedSchoolSourceCorrectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original, cls.expected = school.expected_files(ROOT)

    def fixture(self):
        temporary = tempfile.TemporaryDirectory(prefix='kvl-school-confirmed-')
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        for name, raw in self.original.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        replacement = patch.object(school, 'git_read', side_effect=lambda _root, name: self.original[name])
        replacement.start()
        self.addCleanup(replacement.stop)
        return root

    def test_all_1164_rows_differ_only_in_owner_confirmed_names_and_one_position(self):
        original = school.decode(self.original)
        actual = school.decode({p: (ROOT / p).read_bytes() for p in school.FILES})
        self.assertEqual(len(actual), 1164)
        by_id = {p[0]: p for p in actual}
        for player_id, before, after, dob, name, number, position, _, _ in school.CONFIRMED:
            row = by_id[player_id]
            self.assertEqual((row[1], row[5], row[7], row[8], row[10]),
                             (after, dob, name, number, position))
            row[1] = before
            if player_id == 'KVL-P-001317':
                self.assertEqual(row[15][0][5], 'OH')
                row[10] = row[15][0][5] = 'OP'
        self.assertEqual(actual, original)
        self.assertFalse(school.verify(ROOT)['production_deployed'])

    def test_same_approved_correction_is_idempotent(self):
        root = self.fixture()
        self.assertEqual(school.apply(root), list(school.FILES))
        self.assertEqual(school.apply(root), [])
        self.assertEqual({p: (root / p).read_bytes() for p in self.expected}, self.expected)

    def test_any_unreviewed_source_or_metadata_change_blocks_before_writes(self):
        for path in (school.META, school.FILES[2]):
            with self.subTest(path=path):
                root = self.fixture()
                target = root / path
                target.write_bytes(target.read_bytes() + b' ')
                before = {p: (root / p).read_bytes() for p in self.original}
                with self.assertRaisesRegex(ValueError, 'SOURCE_DRIFT'):
                    school.apply(root)
                self.assertEqual(before, {p: (root / p).read_bytes() for p in before})

    def test_interrupted_chunk_application_cannot_pass_and_can_resume_exactly(self):
        root = self.fixture()
        path = school.FILES[0]
        (root / path).write_bytes(self.expected[path])
        with self.assertRaisesRegex(ValueError, 'POSTIMAGE'):
            school.verify(root)
        self.assertEqual(school.apply(root), list(school.FILES[1:]))
        school.verify(root)

    def test_main_sync_preserves_only_observed_note_and_prior_position_review(self):
        path = migration.ROSTER
        old = json.loads(subprocess.check_output(['git', 'show', migration.BASELINE + ':' + path], cwd=ROOT))
        reference = json.loads(migration.baseline_bytes(ROOT, path))
        old['KAL']['players'][9]['sourceNote'] = reference['KAL']['players'][9]['sourceNote']
        self.assertEqual(old, reference)
        kim = next(p for p in reference['KAL']['players'] if p['name'] == '김영태')
        self.assertEqual((kim['position'], kim['lastChangeSource']),
                         ('MB', 'https://kovo.co.kr/news/official-notices/157686'))


if __name__ == '__main__':
    unittest.main()
