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
        self.assertNotIn('retirement_verified_from_head', result)
        self.assertNotIn('retirement_manifest_sha256', result)

    def install_manifest(self, value=None, raw=None):
        self.write(retirement._MANIFEST,
                   raw if raw is not None else self.json_bytes(value or self.applied()))
        self.commit()

    def assert_committed_blocked(self, expected=None):
        result = retirement.committed_retirement_check(self.root)
        self.assertEqual(result['id'], 'security:retirement')
        self.assertEqual(result['outcome'], 'FAIL', result)
        self.assertTrue(result['complete'])
        self.assertEqual(result['covered_entities'], [])
        self.assertNotIn('retirement_verified_from_head', result)
        self.assertNotIn('retirement_manifest_sha256', result)
        self.assertNotIn('retirement_contract_id', result)
        if expected:
            self.assertIn(expected, result['findings'][0]['actual'])
        return result

    def test_committed_manifest_pass_proves_exact_bytes_without_writes(self):
        self.install_manifest()
        before = self.head(), self.git('status', '--porcelain')
        manifest, digest = retirement.load_committed_retirement_manifest(self.root)
        raw = (self.root / retirement._MANIFEST).read_bytes()
        self.assertEqual(manifest, self.applied())
        self.assertEqual(digest, sha256(raw).hexdigest())
        result = retirement.committed_retirement_check(self.root)
        self.assertEqual(result['outcome'], 'PASS', result)
        self.assertTrue(result['complete'])
        self.assertEqual(result['count'], 1)
        self.assertEqual(result['covered_entities'], [self.original])
        self.assertEqual(result['findings'], [])
        self.assertIs(result['retirement_verified_from_head'], True)
        self.assertEqual(result['retirement_contract_id'], self.contract['retirement_id'])
        self.assertEqual(result['retirement_manifest_sha256'], digest)
        self.assertEqual(before, (self.head(), self.git('status', '--porcelain')))

    def test_missing_manifest_fails_mandatory_check(self):
        self.assert_committed_blocked('FILE_UNAVAILABLE')

    def test_untracked_manifest_does_not_authorize_retirement(self):
        self.write(retirement._MANIFEST, self.json_bytes(self.applied()))
        self.assert_committed_blocked('COMMITTED_FILE_MISSING')

    def test_manifest_working_tree_bytes_must_match_head(self):
        self.install_manifest()
        with (self.root / retirement._MANIFEST).open('ab') as stream:
            stream.write(b'\n')
        self.assert_committed_blocked('COMMITTED_BYTES_MISMATCH')

    def test_manifest_hash_tracks_exact_committed_format(self):
        self.install_manifest()
        first = retirement.committed_retirement_check(self.root)['retirement_manifest_sha256']
        raw = (self.root / retirement._MANIFEST).read_bytes() + b'\n'
        self.install_manifest(raw=raw)
        result = retirement.committed_retirement_check(self.root)
        self.assertEqual(result['outcome'], 'PASS', result)
        self.assertNotEqual(first, result['retirement_manifest_sha256'])
        self.assertEqual(result['retirement_manifest_sha256'], sha256(raw).hexdigest())

    def test_malformed_manifest_fails_without_leaking_content(self):
        self.install_manifest(raw=b'{"SYNTHETIC_PRIVATE_SENTINEL":')
        result = self.assert_committed_blocked('INVALID_EVIDENCE_JSON')
        self.assertNotIn('SYNTHETIC_PRIVATE_SENTINEL', json.dumps(result))
        self.assertNotIn(str(self.root), json.dumps(result))

    def test_duplicate_manifest_keys_fail_even_when_values_equal(self):
        raw = self.json_bytes(self.applied()).rstrip()
        self.install_manifest(raw=raw[:-1] + b', "status": "APPLIED"}\n')
        self.assert_committed_blocked('INVALID_EVIDENCE_JSON')

    def test_nonfinite_manifest_values_fail(self):
        for value in (b'NaN', b'Infinity', b'-Infinity'):
            with self.subTest(value=value):
                self.install_manifest(raw=b'{"status": ' + value + b'}')
                self.assert_committed_blocked('INVALID_EVIDENCE_JSON')

    def test_nonobject_manifest_fails(self):
        for value in (b'[]', b'null', b'"APPLIED"'):
            with self.subTest(value=value):
                self.install_manifest(raw=value)
                self.assert_committed_blocked('MANIFEST_INVALID')

    def test_manifest_proposal_is_not_verified_without_proof(self):
        self.install_manifest(value=retirement.candidate_manifest())
        result = retirement.committed_retirement_check(self.root)
        self.assertEqual(result['outcome'], 'NOT VERIFIED')
        self.assertFalse(result['complete'])
        self.assertNotIn('retirement_verified_from_head', result)

    def test_manifest_changed_contract_cannot_authorize_different_target(self):
        value = self.applied()
        value['original']['path'] = 'data/master/unapproved.json'
        self.install_manifest(value=value)
        self.assert_committed_blocked('MANIFEST_CONTRACT_MISMATCH')

    def test_manifest_symlink_rejected_on_disk(self):
        self.install_manifest()
        path = self.root / retirement._MANIFEST
        raw = path.read_bytes()
        self.write('manifest-target.json', raw)
        path.unlink()
        path.symlink_to(self.root / 'manifest-target.json')
        self.assert_committed_blocked('UNSAFE_PATH')

    def test_manifest_committed_symlink_cannot_be_hidden_by_regular_file(self):
        self.install_manifest()
        path = self.root / retirement._MANIFEST
        raw = path.read_bytes()
        path.unlink()
        path.symlink_to('manifest-target.json')
        self.commit()
        path.unlink()
        path.write_bytes(raw)
        self.assert_committed_blocked('COMMITTED_FILE_NOT_REGULAR')

    def test_committed_manifest_does_not_waive_archive_verification(self):
        self.install_manifest()
        self.write(self.archive, b'PLACEHOLDER\n')
        self.commit()
        self.assert_committed_blocked('ARCHIVE_BYTES_MISMATCH')

    def test_committed_manifest_does_not_waive_replacement_verification(self):
        self.install_manifest()
        self.write(self.contract['replacements']['legacy']['path'], b'{"matches": []}')
        self.commit()
        self.assert_committed_blocked('REPLACEMENT_DIGEST_MISMATCH')

    def test_imported_docs_runtime_module_blocks(self):
        self.write('app.js', b'import "./docs/runtime.mjs";')
        self.write('docs/runtime.mjs', f'fetch({json.dumps(self.original)});'.encode())
        self.commit()
        self.assert_blocked('RUNTIME_REFERENCE_PRESENT')

    def test_archive_html_runtime_reference_blocks(self):
        self.write('archive/old-page.html',
                   f'<script>fetch({json.dumps(self.original)});</script>'.encode())
        self.commit()
        self.assert_blocked('RUNTIME_REFERENCE_PRESENT')

    def test_document_json_evidence_can_preserve_historical_path(self):
        self.write('docs/history.json', self.json_bytes({'retired_path': self.original}))
        self.write('archive/history.json', self.json_bytes({'retired_path': self.original}))
        self.commit()
        self.assertEqual(self.validate()['outcome'], 'PASS')

    def test_actual_core_module_is_scanned_without_reference_exception(self):
        core_path = Path(retirement.__file__).with_name('core.py')
        self.write('scripts/quality_audit/core.py', core_path.read_bytes())
        self.install_manifest()
        result = retirement.committed_retirement_check(self.root)
        self.assertEqual(result['outcome'], 'PASS', result)


if __name__ == '__main__':
    unittest.main()
