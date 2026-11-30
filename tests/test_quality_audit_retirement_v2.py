"""Synthetic retirement acceptance tests; never modify production data."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts.quality_audit import retirement_v2 as retirement


class RetirementEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.contract = deepcopy(retirement.CONTRACT)
        self.git('init', '-q')
        self.git('config', 'user.email', 'synthetic@example.invalid')
        self.git('config', 'user.name', 'Synthetic retirement fixture')
        self.git('config', 'commit.gpgsign', 'false')
        self.row = {
            'match_id': 'SYNTHETIC-MATCH-1', 'competition_id': 'SYNTHETIC-COMP-1',
            'date_kst': '2026-01-01', 'time_kst': '12:34', 'status': 'completed',
            'home': {'name_ko': 'Synthetic home'}, 'away': {'name_ko': 'Synthetic away'},
            'score': {'home_sets': 3, 'away_sets': 2},
            'source_ids': ['synthetic-source'], 'additional_preserved_field': 'complete original dict',
        }
        previous = {'competition_id': 'SYNTHETIC-COMP-1', 'timezone': 'Asia/Seoul',
                    'generated_at': '2026-01-01', 'matches': [self.row]}
        prior_raw = self.json_bytes(previous)
        self.write(self.original, prior_raw)
        self.commit()
        prior_commit = self.head()
        self.contract['prior_valid'].update(commit=prior_commit,
            blob=self.git('rev-parse', f'HEAD:{self.original}').strip(),
            sha256=sha256(prior_raw).hexdigest(), bytes=len(prior_raw), match_count=1,
            competition_id='SYNTHETIC-COMP-1')
        self.write(self.original, b'PLACEHOLDER')
        self.commit()
        self.contract['original']['introduced_commit'] = self.head()
        self.engine_row = {
            'id': self.row['match_id'], 'date': self.row['date_kst'], 'time': self.row['time_kst'],
            'home': {'name': self.row['home']['name_ko']},
            'away': {'name': self.row['away']['name_ko']}, 'score': {'home': 3, 'away': 2},
        }
        self.write_replacement('legacy', {'matches': [deepcopy(self.row)]})
        self.write_replacement('engine', {'matches': [deepcopy(self.engine_row)]})
        self.write(self.archive, b'PLACEHOLDER')
        (self.root / self.original).unlink()
        self.write('app.js', b'console.log("synthetic app");\n')
        self.commit()
        self.patch_contract = patch.object(retirement, 'CONTRACT', self.contract)
        self.patch_contract.start()
        self.addCleanup(self.patch_contract.stop)

    @property
    def original(self):
        return self.contract['original']['path']

    @property
    def archive(self):
        return self.contract['archive']['path']

    def git(self, *args):
        result = subprocess.run(['git', '-C', str(self.root), *args],
                                capture_output=True, check=True, timeout=15)
        return result.stdout.decode()

    def head(self):
        return self.git('rev-parse', 'HEAD').strip()

    def commit(self):
        self.git('add', '--all')
        self.git('commit', '-qm', 'synthetic test evidence')

    @staticmethod
    def json_bytes(value):
        return (json.dumps(value, ensure_ascii=False, sort_keys=True) + '\n').encode()

    def write(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def write_replacement(self, kind, value):
        data = self.json_bytes(value)
        metadata = self.contract['replacements'][kind]
        self.write(metadata['path'], data)
        metadata.update(sha256=sha256(data).hexdigest(), match_count=len(value['matches']))

    def applied(self):
        value = retirement.candidate_manifest()
        value['status'] = 'APPLIED'
        return value

    def validate(self, manifest=None):
        return retirement.validate_retirement(self.root, manifest or self.applied())

    def assert_blocked(self, expected=None, manifest=None):
        result = self.validate(manifest)
        self.assertEqual(result['outcome'], 'FAIL', result)
        self.assertEqual(result['preserved_prior_matches'], 0)
        if expected:
            self.assertIn(expected, result['blockers'])
        return result

    def test_simulated_applied_retirement_passes_read_only(self):
        def snapshot():
            files = {name: sha256((self.root / name).read_bytes()).hexdigest()
                     for name in self.git('ls-files', '-z').split('\0') if name}
            return self.git('status', '--porcelain'), self.head(), self.git('ls-files', '-s'), files
        before = snapshot()
        result = self.validate()
        self.assertEqual(result['outcome'], 'PASS', result)
        self.assertEqual(result['preserved_prior_matches'], 1)
        self.assertEqual(before, snapshot())
        self.assertFalse((self.root / self.original).exists())
        self.assertEqual((self.root / self.archive).read_bytes(), b'PLACEHOLDER')

    def test_proposal_never_passes_even_with_complete_simulated_evidence(self):
        result = self.validate(retirement.candidate_manifest(self.root))
        self.assertEqual(result['outcome'], 'NOT VERIFIED')
        self.assertEqual(result['blockers'], ['PROPOSAL_NOT_APPLIED'])
        self.assertEqual(retirement.retirement_check(self.root, retirement.candidate_manifest())['complete'], False)

    def test_still_present_original_blocks(self):
        for raw in (b'PLACEHOLDER', b'"PLACEHOLDER"', b'{"matches": []}'):
            with self.subTest(raw=raw):
                self.write(self.original, raw)
                self.assert_blocked('ORIGINAL_STILL_PRESENT')

    def test_uncommitted_deletion_does_not_prove_retirement(self):
        self.write(self.original, b'PLACEHOLDER')
        self.commit()
        (self.root / self.original).unlink()
        self.assert_blocked('ORIGINAL_STILL_IN_HEAD')

    def test_missing_archive_blocks(self):
        (self.root / self.archive).unlink()
        self.assert_blocked('FILE_UNAVAILABLE')

    def test_archive_must_preserve_exact_bytes(self):
        for raw in (b'PLACEHOLDER\n', b'"PLACEHOLDER"', b'{}', b''):
            with self.subTest(raw=raw):
                self.write(self.archive, raw)
                self.assert_blocked('ARCHIVE_BYTES_MISMATCH')

    def test_untracked_archive_is_not_committed_evidence(self):
        self.git('rm', '--cached', self.archive)
        self.git('commit', '-qm', 'synthetic untracked archive')
        self.assert_blocked('COMMITTED_FILE_MISSING')

    def test_committed_symlink_cannot_be_disguised_as_regular_archive_on_disk(self):
        path = self.root / self.archive
        path.unlink()
        path.symlink_to('PLACEHOLDER')
        self.commit()
        path.unlink()
        path.write_bytes(b'PLACEHOLDER')
        self.assert_blocked('COMMITTED_FILE_NOT_REGULAR')

    def test_manifest_alone_cannot_authorize_other_data_or_digest(self):
        for section, key, value in (
            ('original', 'path', 'data/master/other.json'),
            ('original', 'sha256', '0' * 64),
            ('original', 'bytes', 12),
            ('archive', 'path', 'archive/fake.txt'),
            ('prior_valid', 'blob', '0' * 40),
        ):
            with self.subTest(section=section, key=key):
                manifest = self.applied()
                manifest[section][key] = value
                self.assert_blocked('MANIFEST_CONTRACT_MISMATCH', manifest)
        for value in ({}, [], None, {'status': 'APPLIED'}):
            result = retirement.validate_retirement(self.root, value)
            self.assertEqual(result['outcome'], 'FAIL')

    def test_unknown_status_and_contract_fields_block(self):
        for status in ('PASS', 'RETIRED', '', None):
            manifest = self.applied()
            manifest['status'] = status
            self.assert_blocked('MANIFEST_STATUS_INVALID', manifest)
        manifest = self.applied()
        manifest['approval_override'] = True
        self.assert_blocked('MANIFEST_CONTRACT_MISMATCH', manifest)
        manifest = self.applied()
        manifest['schema_version'] = True
        self.assert_blocked('MANIFEST_CONTRACT_MISMATCH', manifest)

    def test_archive_path_safety(self):
        for name in ('../outside', '/tmp/outside', 'archive/../outside',
                     'archive\\outside', 'archive//outside', 'archive/./outside'):
            with self.subTest(name=name):
                self.contract['archive']['path'] = name
                self.assert_blocked('UNSAFE_PATH')

    def test_symlink_archive_or_parent_blocks(self):
        path = self.root / self.archive
        path.unlink()
        path.symlink_to(self.root / 'app.js')
        self.assert_blocked('UNSAFE_PATH')
        path.unlink()
        parent = path.parent
        parent.rmdir()
        parent.symlink_to(self.root)
        self.assert_blocked('UNSAFE_PATH')

    def test_json_archive_is_forbidden(self):
        self.contract['archive']['path'] = 'archive/placeholder.json'
        self.assert_blocked('ARCHIVE_MUST_BE_NON_JSON')

    def test_historical_commit_and_blob_are_verified(self):
        self.contract['prior_valid']['blob'] = '0' * 40
        self.assert_blocked('HISTORICAL_OBJECT_MISMATCH')

    def test_missing_history_never_passes(self):
        self.contract['prior_valid']['commit'] = '0' * 40
        self.assert_blocked('HISTORY_UNAVAILABLE')

    def test_history_must_be_ancestor_of_applied_head(self):
        self.contract['original']['introduced_commit'] = self.contract['prior_valid']['commit']
        self.contract['prior_valid']['commit'] = self.head()
        self.assert_blocked('HISTORY_UNAVAILABLE')

    def test_changed_replacement_file_cannot_change_its_own_binding(self):
        path = self.contract['replacements']['legacy']['path']
        self.write(path, self.json_bytes({'matches': []}))
        self.assert_blocked('REPLACEMENT_DIGEST_MISMATCH')

    def test_replacement_must_be_committed(self):
        changed = deepcopy(self.row)
        changed['extra'] = 'uncommitted'
        self.write_replacement('legacy', {'matches': [changed]})
        self.assert_blocked('COMMITTED_BYTES_MISMATCH')

    def test_every_field_of_prior_row_must_survive_even_if_digest_reviewed(self):
        changed = deepcopy(self.row)
        del changed['additional_preserved_field']
        self.write_replacement('legacy', {'matches': [changed]})
        self.commit()
        self.assert_blocked('PRIOR_ROW_NOT_PRESERVED')

    def test_prior_row_cannot_be_replaced_by_different_id(self):
        changed = deepcopy(self.row)
        changed['match_id'] = 'SYNTHETIC-OTHER'
        self.write_replacement('legacy', {'matches': [changed]})
        self.commit()
        self.assert_blocked('PRIOR_ROW_NOT_PRESERVED')

    def test_duplicate_match_ids_block_even_if_digest_reviewed(self):
        self.write_replacement('legacy', {'matches': [deepcopy(self.row), deepcopy(self.row)]})
        self.commit()
        self.assert_blocked('MATCH_ID_DUPLICATE')

    def test_declared_match_count_is_verified(self):
        self.contract['replacements']['legacy']['match_count'] = 2
        self.assert_blocked('MATCH_COUNT_MISMATCH')

    def test_engine_date_time_teams_and_score_must_agree(self):
        for field, value in (('date', '2099-01-01'), ('time', '23:59'),
                             ('home', {'name': 'changed'}), ('away', {'name': 'changed'}),
                             ('score', {'home': 0, 'away': 0})):
            with self.subTest(field=field):
                row = deepcopy(self.engine_row)
                row[field] = value
                self.write_replacement('engine', {'matches': [row]})
                self.commit()
                self.assert_blocked('ENGINE_ROW_MISMATCH')

    def test_runtime_path_and_basename_references_block(self):
        for reference in (self.original, Path(self.original).name):
            with self.subTest(reference=reference):
                self.write('app.js', f'fetch({json.dumps(reference)});'.encode())
                self.commit()
                self.assert_blocked('RUNTIME_REFERENCE_PRESENT')

    def test_runtime_workflow_reference_blocks(self):
        self.write('.github/workflows/active.yml', f'run: cat {self.original}\n'.encode())
        self.commit()
        self.assert_blocked('RUNTIME_REFERENCE_PRESENT')

    def test_committed_runtime_reference_cannot_be_hidden_by_working_tree_edit(self):
        self.write('app.js', f'fetch({json.dumps(self.original)});'.encode())
        self.commit()
        self.write('app.js', b'console.log("hidden reference");')
        self.assert_blocked('RUNTIME_REFERENCE_PRESENT')

    def test_historical_document_and_test_references_are_not_runtime(self):
        self.write('docs/history.md', self.original.encode())
        self.write('tests/history_test.py', self.original.encode())
        self.commit()
        self.assertEqual(self.validate()['outcome'], 'PASS')

    def test_result_never_serializes_original_match_or_exception_details(self):
        self.write(self.archive, b'SYNTHETIC_PRIVATE_SENTINEL')
        result = self.assert_blocked('ARCHIVE_BYTES_MISMATCH')
        serialized = json.dumps(result)
        self.assertNotIn('SYNTHETIC_PRIVATE_SENTINEL', serialized)
        self.assertNotIn('Synthetic home', serialized)
        self.assertNotIn(str(self.root), serialized)

    def test_standalone_adapter_does_not_resolve_security_json_scope(self):
        result = retirement.retirement_check(self.root, self.applied())
        self.assertEqual(result['id'], 'security:retirement')
        self.assertEqual(result['outcome'], 'PASS')
        self.assertNotEqual(result['id'], 'security:json')


if __name__ == '__main__':
    unittest.main()
