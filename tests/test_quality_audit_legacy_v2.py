"""Existing publication evidence never grants approval to changed/private rows."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import subprocess
import unittest
from unittest.mock import patch

from scripts.quality_audit import checks
from scripts.quality_audit import legacy_publication_v2 as publication
from scripts.quality_audit.legacy_publication_v2 import (
    MANIFEST_PATH, has_existing_file_review, load_existing_reviews,
)


class LegacyPublicationEvidence(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.path = 'data/public-players.json'
        self.rows = [{'player_id': 'PUBLIC-1'}, {'playerId': 'PUBLIC-2'}]
        self.write(self.path, self.rows)
        evidence = self.root / 'docs/review.md'
        evidence.parent.mkdir(parents=True)
        evidence.write_text('Explicit synthetic publication review; no real player data.\n')
        self.entry = dict(access_level='PUBLIC', record_status='VERIFIED',
            source_ids=['SYNTHETIC-APPROVED-SOURCE'], verified_at='2026-11-30',
            sha256=hashlib.sha256((self.root / self.path).read_bytes()).hexdigest(), evidence='docs/review.md')
        self.manifest = dict(schema_version=1, files={self.path: self.entry})
        self.write(MANIFEST_PATH, self.manifest)
        # Synthetic approvals are explicitly confined to this fixture. The real
        # frozen contract must never learn approvals from a candidate manifest.
        approved = dict(deepcopy(self.entry),
                        evidence_sha256=hashlib.sha256(evidence.read_bytes()).hexdigest(),
                        legacy_object_count=2)
        contract_patch = patch.object(publication, 'FROZEN_REVIEW_CONTRACT', {self.path: approved})
        contract_patch.start()
        self.addCleanup(contract_patch.stop)

    def write(self, relative, payload):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload))

    def inspect(self):
        return checks.security(self.root, [self.path])

    def test_exact_existing_approval_classifies_all_objects_without_source_mutation(self):
        before = (self.root / self.path).read_bytes()
        scan, legacy = self.inspect()
        self.assertEqual(scan['outcome'], 'PASS')
        self.assertEqual(legacy['outcome'], 'PASS')
        self.assertEqual(legacy['count'], 2)  # scope remains every original object
        self.assertIn('일치: 2; 미검증: 0', legacy['note'])
        self.assertEqual((self.root / self.path).read_bytes(), before)

    def test_hash_change_or_unlisted_sibling_never_inherits_approval(self):
        self.write(self.path, self.rows + [{'playerId': 'PUBLIC-3'}])
        self.assertEqual(self.inspect()[1]['outcome'], 'NOT VERIFIED')
        self.assertEqual(self.inspect()[1]['count'], 3)
        self.write('data/sibling.json', self.rows)
        self.assertEqual(checks.security(self.root, ['data/sibling.json'])[1]['outcome'], 'NOT VERIFIED')

    def test_new_self_declared_manifest_entry_with_arbitrary_evidence_never_grants_approval(self):
        path = 'data/not-previously-approved.json'
        self.write(path, [{'player_id': 'SYNTHETIC-UNREVIEWED'}])
        (self.root / 'docs/unrelated.md').write_text('Unrelated synthetic release note')
        self.manifest['files'][path] = dict(access_level='PUBLIC', record_status='VERIFIED',
            source_ids=['INVENTED-SYNTHETIC-SOURCE'], verified_at='2099-01-01',
            sha256=hashlib.sha256((self.root / path).read_bytes()).hexdigest(), evidence='docs/unrelated.md')
        self.write(MANIFEST_PATH, self.manifest)
        scan, legacy = checks.security(self.root, [path])
        self.assertEqual(scan['outcome'], 'PASS')
        self.assertEqual(legacy['count'], 1)
        self.assertEqual(legacy['outcome'], 'NOT VERIFIED')

    def test_updated_data_and_matching_new_manifest_hash_still_require_rereview(self):
        self.write(self.path, self.rows + [{'playerId': 'PUBLIC-3'}])
        self.entry['sha256'] = hashlib.sha256((self.root / self.path).read_bytes()).hexdigest()
        self.write(MANIFEST_PATH, self.manifest)
        self.assertEqual(self.inspect()[1]['outcome'], 'NOT VERIFIED')
        self.assertEqual(self.inspect()[1]['count'], 3)

    def test_valid_but_changed_source_timestamp_or_evidence_path_requires_rereview(self):
        (self.root / 'docs/other.md').write_bytes((self.root / 'docs/review.md').read_bytes())
        for field, value in (
            ('source_ids', ['OTHER-SYNTHETIC-SOURCE']),
            ('source_ids', ['SYNTHETIC-APPROVED-SOURCE', 'EXTRA-SOURCE']),
            ('verified_at', '2099-01-01'),
            ('verified_at', '2026-11-29'),
            ('evidence', 'docs/other.md'),
        ):
            with self.subTest(field=field, value=value):
                altered = deepcopy(self.manifest)
                altered['files'][self.path][field] = value
                self.write(MANIFEST_PATH, altered)
                self.assertEqual(self.inspect()[1]['outcome'], 'NOT VERIFIED')

    def test_nonempty_evidence_changed_at_same_path_cannot_reuse_approval(self):
        (self.root / 'docs/review.md').write_text('Different nonempty document with no approval.')
        self.assertEqual(self.inspect()[1]['outcome'], 'NOT VERIFIED')

    def test_missing_empty_wrong_or_unreadable_review_metadata_blocks(self):
        for field, values in {
            'access_level': [None, 'PRIVATE'], 'record_status': [None, 'DRAFT'],
            'source_ids': [None, [], [''], 'SOURCE'], 'verified_at': [None, '', 'unverified'],
            'sha256': [None, 'f' * 64], 'evidence': [None, 'docs/missing.md', '../outside.md'],
        }.items():
            for value in values:
                with self.subTest(field=field, value=value):
                    altered = deepcopy(self.manifest)
                    altered['files'][self.path][field] = value
                    self.write(MANIFEST_PATH, altered)
                    self.assertEqual(self.inspect()[1]['outcome'], 'NOT VERIFIED')
        self.write(MANIFEST_PATH, self.manifest)
        (self.root / 'docs/review.md').write_text('   \n')
        self.assertEqual(self.inspect()[1]['outcome'], 'NOT VERIFIED')
        (self.root / MANIFEST_PATH).write_text('invalid JSON')
        self.assertEqual(load_existing_reviews(self.root), {})
        self.assertEqual(self.inspect()[1]['outcome'], 'NOT VERIFIED')

    def test_explicit_nonpublic_unreviewed_or_secret_fields_cannot_be_overridden(self):
        for unsafe in ({'access_level': 'PRIVATE'}, {'accessLevel': 'MEMBER'},
                       {'record_status': 'DRAFT'}, {'access_token': 'SYNTHETIC-SECRET'}):
            with self.subTest(unsafe=unsafe):
                self.write(self.path, [dict(player_id='PUBLIC-1', **unsafe)])
                self.entry['sha256'] = hashlib.sha256((self.root / self.path).read_bytes()).hexdigest()
                self.write(MANIFEST_PATH, self.manifest)
                scan, _ = self.inspect()
                self.assertEqual(scan['outcome'], 'FAIL')
                self.assertTrue(scan['findings'])

    def test_symlink_review_and_data_paths_cannot_grant_classification(self):
        target = self.root / 'docs/actual.md'
        target.write_text('Synthetic evidence')
        (self.root / 'docs/review.md').unlink()
        (self.root / 'docs/review.md').symlink_to(target)
        self.assertEqual(self.inspect()[1]['outcome'], 'NOT VERIFIED')
        (self.root / 'docs/review.md').unlink()
        (self.root / 'docs/review.md').write_text('Synthetic evidence')
        (self.root / self.path).rename(self.root / 'data/actual.json')
        (self.root / self.path).symlink_to(self.root / 'data/actual.json')
        self.assertFalse(has_existing_file_review(self.root, self.path, self.manifest['files']))

    def test_mixed_reviewed_and_unreviewed_files_retain_complete_count_and_block(self):
        self.write('data/unreviewed.json', [{'playerId': 'UNKNOWN-1'}])
        scan, legacy = checks.security(self.root, [self.path, 'data/unreviewed.json'])
        self.assertEqual(scan['outcome'], 'PASS')
        self.assertEqual(legacy['count'], 3)
        self.assertEqual(legacy['outcome'], 'NOT VERIFIED')
        self.assertIn('일치: 2; 미검증: 1', legacy['note'])


class ExistingBridgeEvidenceCorrection(unittest.TestCase):
    def test_production_contract_is_exactly_ten_previously_reviewed_files_and_731_objects(self):
        expected = {
            'data/draft-applicants/2026-27/player-links.json': (117, '55cf2901eb763dba3b4545c4016ef9972cf845d06df98f81627a8e90ca883c10'),
            'data/drafts/2026-27/men.json': (42, '302dab6456a78099f9678ee76ab4564fa867b9f05e9c3af3436e9865b571370f'),
            'data/drafts/2026-27/women.json': (34, '448554cc37ea1021567d32b366427e9b87bc4b22e978cb81ceae2d335797c2ce'),
            'data/player-updates/pilot.json': (1, '1c5216a1e7d535c6b9550e0a8f3c642d4026e40a2e5cafa5c4a233d306a0465d'),
            'data/player-updates/pilot_verification.json': (1, '699363f80d3e380d9c180eec35e05b5fe9fbeaa4fb3078611c988b398275a5a4'),
            'data/player-updates/current_value_pilot.json': (1, '8937e89ede374c7010b77e4efe0395f367fe18246058886ae863e62d27a3a5cc'),
            'data/player-updates/current_value_verification.json': (3, 'db00e41fa7c3212c3eb8b98f077f406cf643fe6a3f685d5b096bdc68ba74a8e9'),
            'data/kovo/official-notices/2026-27/draft_registration_bridge.json': (60, '00174e9b007701e6aed2a09ec9ba2e63a9b6584551c5911d610a12513a78e84b'),
            'data/competitions/vnl-men-2026/data.json': (284, '94ae2407656360ed48e7d71f9ea144765b634282f375541b3b9d24877a998f18'),
            'data/team-rosters/v-league/profile-enrichment-2026-27-v1.json': (188, '2a4e3bb309fc24e521376d88a202d909f0d3b8e7e4950bdfca0c411fc95e15b6'),
        }
        root = Path(__file__).resolve().parents[1]
        self.assertEqual(set(publication.FROZEN_REVIEW_CONTRACT), set(expected))
        reviews = load_existing_reviews(root)
        for path, (count, digest) in expected.items():
            with self.subTest(path=path):
                approved = publication.FROZEN_REVIEW_CONTRACT[path]
                self.assertEqual(approved['sha256'], digest)
                self.assertEqual(approved['legacy_object_count'], count)
                self.assertEqual(approved['evidence_sha256'],
                                 hashlib.sha256((root / approved['evidence']).read_bytes()).hexdigest())
                self.assertTrue(has_existing_file_review(root, path, reviews))
                self.assertEqual(checks.security(root, [path])[1]['count'], count)
        scan, legacy = checks.security(root, list(expected))
        self.assertEqual(scan['outcome'], 'PASS')
        self.assertEqual(legacy['outcome'], 'PASS')
        self.assertEqual(legacy['count'], 731)

    def test_main_review_covers_exact_previously_approved_bridge_without_reclassification(self):
        root = Path(__file__).resolve().parents[1]
        path = 'data/kovo/official-notices/2026-27/draft_registration_bridge.json'
        entry = load_existing_reviews(root)[path]
        self.assertEqual(entry['sha256'], '00174e9b007701e6aed2a09ec9ba2e63a9b6584551c5911d610a12513a78e84b')
        self.assertEqual(entry['access_level'], 'PUBLIC')
        self.assertEqual(entry['record_status'], 'VERIFIED')
        self.assertEqual(entry['verified_at'], '2026-11-15T00:01:29.475949Z')
        self.assertEqual(entry['evidence'], 'docs/validation/vleague-roster-profile-v2-20261118.md')
        previous = entry['evidence_history'][0]
        self.assertEqual(previous['path'], 'docs/validation/kovo-draft-roster-automation-20261114.md')
        self.assertEqual(previous['approved_manifest_commit'], 'be7d39dee62abb8b02cb510930757a7e0a0bfb64')
        self.assertEqual(previous['replacement_evidence_commit'], 'b3d97b603172120c1f9c8aa02e26e73394ceff81')
        self.assertEqual(previous['reviewed_sha256'], entry['sha256'])
        evidence = (root / entry['evidence']).read_text()
        self.assertIn('승인된 bridge, education 두 JSON SHA-256을 기존 파일과 병합해 보존', evidence)
        self.assertIn('등록된 32명', evidence)
        self.assertTrue(has_existing_file_review(root, path, {path: entry}))


class RecoveredDraftLinksPublication(unittest.TestCase):
    PATH = 'data/draft-applicants/2026-27/player-links.json'
    INITIAL = 'add97ace88746f7af0ecb3df5295226fa85b60f9'
    REVIEWED = '9e91dade1efa8086627c345e76c7151a2ee7f087'

    def setUp(self):
        self.root = Path(__file__).resolve().parents[1]

    def historical(self, commit, path):
        return subprocess.run(['git', 'show', commit + ':' + path], cwd=self.root,
                              capture_output=True, check=True).stdout

    def test_exact_approved_bytes_preserve_99_links_and_only_six_approved_changes(self):
        current = (self.root / self.PATH).read_bytes()
        self.assertEqual(current, self.historical(self.REVIEWED, self.PATH))
        before = json.loads(self.historical(self.INITIAL, self.PATH))
        after = json.loads(current)
        before = {row['applicant_id']: row for row in before['links']}
        after = {row['applicant_id']: row for row in after['links']}
        self.assertEqual(len(before), 117)
        self.assertEqual(set(before), set(after))
        self.assertEqual(sum(row['profile_verified'] is True for row in before.values()), 99)
        self.assertTrue(all(after[key] == row for key, row in before.items() if row['profile_verified']))
        changed = [key for key in after if before[key] != after[key]]
        self.assertEqual(len(changed), 6)
        for key in changed:
            self.assertTrue(after[key]['profile_verified'])
            self.assertEqual(after[key]['status'], 'matched')
            self.assertTrue(any(e.get('correction_id') and e.get('reviewed_at') == '2026-10-24'
                                for e in after[key]['evidence']))

    def test_publication_review_does_not_promote_twelve_unresolved_identity_rows(self):
        raw = (self.root / self.PATH).read_bytes()
        rows = json.loads(raw)['links']
        self.assertEqual(sum(row['profile_verified'] is True for row in rows), 105)
        unresolved = [row for row in rows if row['profile_verified'] is False]
        self.assertEqual(len(unresolved), 12)
        self.assertEqual(sum(row['status'] == 'needs_review' for row in unresolved), 1)
        self.assertEqual(sum(row['status'] == 'unmatched' for row in unresolved), 11)
        self.assertTrue(all(row['player_id'] is None for row in unresolved))
        scan, legacy = checks.security(self.root, [self.PATH])
        self.assertEqual(scan['outcome'], 'PASS')
        self.assertEqual(legacy['outcome'], 'PASS')
        self.assertEqual(legacy['count'], 117)
        self.assertEqual((self.root / self.PATH).read_bytes(), raw)

    def test_existing_approval_documents_and_release_references_are_pinned(self):
        documents = {
            'docs/PLAYER_DRAFT_INTEGRATION_v1.md': ('851387c932f613528894533c428bf90b3cfad83a',
                '78472bb7edcd8eabd6139ca0feed4b8e350d4551653ce708b8e9cdf7e411f6a4'),
            'docs/PLAYER_NAME_REVIEW_20261024.md': (self.REVIEWED,
                '63d77c18ae865666e55ce84d3a947b2adec35ba5b2184ac6cf9e59f6109613e3'),
        }
        for path, (commit, digest) in documents.items():
            with self.subTest(path=path):
                raw = (self.root / path).read_bytes()
                self.assertEqual(hashlib.sha256(raw).hexdigest(), digest)
                self.assertEqual(raw, self.historical(commit, path))
        entry = load_existing_reviews(self.root)[self.PATH]
        self.assertEqual(entry['verified_at'], '2026-10-24')
        self.assertEqual([x['pull_request'] for x in entry['approval_evidence']], [152, 157])
        self.assertEqual([x['commit'] for x in entry['approval_evidence']], [self.INITIAL, self.REVIEWED])
        self.assertTrue(has_existing_file_review(self.root, self.PATH, {self.PATH: entry}))

    def test_unapproved_changelog_is_not_granted_publication_by_shared_review_history(self):
        path = 'data/changelog/player_corrections_v1.json'
        self.assertNotIn(path, publication.FROZEN_REVIEW_CONTRACT)
        self.assertFalse(has_existing_file_review(self.root, path, load_existing_reviews(self.root)))
        result = checks.security(self.root, [path])[1]
        self.assertEqual(result['outcome'], 'NOT VERIFIED')
        self.assertEqual(result['count'], 9)


class ApprovedFinancialFieldRemoval(unittest.TestCase):
    BASELINE = '715e27d2f05c893a9d09359855a604ae8314d9cc'
    SALARY_REMOVAL = '62b436efb2896b9e65c11869408f8fded3af02e1'
    TARGETS = {
        'data/competitions/asian-games-women-2026/rosters.json':
            ('salaryUsd', 168, 'a1aff47ccbe9bf93cf905293b62007f20b418e89262913cc8e35410a24dc9b52'),
        'data/vnl/v25_argentina_belgium.json':
            ('salary', 34, '8ec6d3dd1f4919062b3c1dd2c1f18e75aff74c909714ca7998c79019cb9a9f3c'),
        'data/vnl/v25_usa_iran_slovenia_germany_serbia_turkiye.json':
            ('salary', 99, 'a123b863a43263dcfcc9e6c5bbbdf98be68137f668cb875cf48e1dd1646719ac'),
    }

    @staticmethod
    def flattened(value, path=(), output=None):
        output = {} if output is None else output
        if isinstance(value, dict):
            output[path] = ('dict', None)
            for key, child in value.items():
                ApprovedFinancialFieldRemoval.flattened(child, path + (key,), output)
        elif isinstance(value, list):
            output[path] = ('list', len(value))
            for index, child in enumerate(value):
                ApprovedFinancialFieldRemoval.flattened(child, path + (index,), output)
        else:
            output[path] = (type(value).__name__, value)
        return output

    def test_only_301_approved_fields_removed_all_other_values_and_order_retained(self):
        root = Path(__file__).resolve().parents[1]
        removed_total = 0
        for path, (field, count, digest) in self.TARGETS.items():
            with self.subTest(path=path):
                original = subprocess.check_output(['git', 'show', self.BASELINE + ':' + path], cwd=root)
                self.assertEqual(hashlib.sha256(original).hexdigest(), digest)
                before = self.flattened(json.loads(original))
                archived = subprocess.check_output(['git', 'show', self.SALARY_REMOVAL + ':' + path], cwd=root)
                after = self.flattened(json.loads(archived))
                removed = {p for p in before if p and p[-1] == field}
                self.assertEqual(len(removed), count)
                self.assertTrue(set(after) == set(before) - removed, 'Unapproved field or structural change')
                self.assertTrue(all(after[p] == before[p] for p in after), 'Unapproved value/order change')
                removed_total += len(removed)
        self.assertEqual(removed_total, 301)

    def test_salary_only_archives_do_not_inherit_public_export_approval(self):
        from scripts.quality_audit.export_gate import validate_changed
        root = Path(__file__).resolve().parents[1]
        reviews = load_existing_reviews(root)
        with tempfile.TemporaryDirectory() as temporary:
            archive = Path(temporary)
            for path in self.TARGETS:
                target = archive / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(subprocess.check_output(['git', 'show', self.SALARY_REMOVAL + ':' + path], cwd=root))
                self.assertEqual(validate_changed(archive, [path], reviews), [path])
                evidence = reviews[path]['evidence']
                (archive / evidence).parent.mkdir(parents=True, exist_ok=True)
                (archive / evidence).write_bytes((root / evidence).read_bytes())
                self.assertFalse(has_existing_file_review(archive, path, reviews))
                target.write_bytes((root / path).read_bytes())
                self.assertTrue(has_existing_file_review(archive, path, reviews))
                (archive / evidence).write_bytes(b'changed')
                self.assertFalse(has_existing_file_review(archive, path, reviews))
                target.write_bytes(subprocess.check_output(['git', 'show', self.BASELINE + ':' + path], cwd=root))
                (archive / evidence).write_bytes((root / evidence).read_bytes())
                self.assertFalse(has_existing_file_review(archive, path, reviews))
            self.assertEqual(set(validate_changed(archive, self.TARGETS, reviews)), set(self.TARGETS))
        self.assertEqual(set(publication.ROSTER_PROJECTION_REVIEW), set(self.TARGETS))
        scan, legacy = checks.security(root, list(self.TARGETS))
        self.assertEqual((scan['outcome'], legacy['outcome'], legacy['count']), ('PASS', 'PASS', 301))

    def test_published_projections_keep_order_and_only_reviewed_original_values(self):
        from scripts.quality_audit.export_gate import validate_changed
        root = Path(__file__).resolve().parents[1]
        reviews = load_existing_reviews(root)
        self.assertEqual(validate_changed(root, self.TARGETS, reviews), [])
        expected = {
            'data/competitions/asian-games-women-2026/rosters.json': 'd125b4cf01bef6702918bbbef2ff8008d961a2b4df199d2547ce0f7c35430a56',
            'data/vnl/v25_argentina_belgium.json': '58648258a6baa3c5340930892f23a718dc39cdaaf165630afa7520a58753418c',
            'data/vnl/v25_usa_iran_slovenia_germany_serbia_turkiye.json': '2047dade0c80fca8d55c0c9b2d348c27aec64a6f14677174abe85e59f5f08247',
        }
        for path, digest in expected.items():
            with self.subTest(path=path):
                content = (root / path).read_bytes()
                self.assertEqual(hashlib.sha256(content).hexdigest(), digest)
                self.assertTrue((root / reviews[path]['evidence']).is_file())
                original = json.loads(subprocess.check_output(['git', 'show', self.BASELINE + ':' + path], cwd=root))
                public = json.loads(content)
                before, after = self.flattened(original), self.flattened(public)
                self.assertTrue(all(k in before and v == before[k] for k, v in after.items()))
                self.assertFalse(any(k and k[-1] in {'note', 'salary', 'salaryUsd'} for k in after))
                if isinstance(public, list):
                    self.assertEqual([p['player_id'] for p in original], [p['player_id'] for p in public])
                else:
                    self.assertEqual(list(original), list(public))
                    for team in public:
                        self.assertEqual([p['playerId'] for p in original[team]['players']],
                                         [p['playerId'] for p in public[team]['players']])
                    fixture = root / 'tests/fixtures/competitions/asian-games-women-2026-prototype/rosters.json'
                    self.assertTrue(content == fixture.read_bytes(), 'Prototype still serves a different roster')


class NationalLinkApproval(unittest.TestCase):
    path = 'data/national/player_id_links_v1.json'
    root = Path(__file__).resolve().parents[1]

    def test_approved_three_fields_only(self):
        self.assertEqual(set(publication.NATIONAL_LINK_REVIEW), {self.path})
        body = (self.root / self.path).read_bytes()
        self.assertEqual(hashlib.sha256(body).hexdigest(),
                         '716d6fcd2e5cc9b9916a922a657d0fa9560b60f7b456b724da7f19761a3ec8e3')
        rows = json.loads(body)['links']
        self.assertEqual(len(rows), 158)
        self.assertEqual(len({r['player_id'] for r in rows}), 158)
        self.assertTrue(all(set(r) == {'player_id', 'name_ko', 'birth_date'} for r in rows))
        reviews = load_existing_reviews(self.root)
        self.assertTrue(has_existing_file_review(self.root, self.path, reviews))
        results = checks.security(self.root, [self.path])
        self.assertEqual([r['outcome'] for r in results], ['PASS', 'PASS'])
        self.assertEqual(results[1]['count'], len(rows))
        sibling = 'data/national/other.json'
        self.assertFalse(has_existing_file_review(self.root, sibling, {sibling: reviews[self.path]}))

    def test_review_cannot_follow_changes(self):
        reviews = load_existing_reviews(self.root)
        entry = reviews[self.path]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for relative in (self.path, entry['evidence']):
                (root / relative).parent.mkdir(parents=True, exist_ok=True)
                (root / relative).write_bytes((self.root / relative).read_bytes())
            self.assertTrue(has_existing_file_review(root, self.path, reviews))
            for key, value in [('source_ids', ['other']), ('verified_at', '2026-12-14'),
                               ('record_status', 'DRAFT'), ('access_level', 'PRIVATE')]:
                candidate = {self.path: dict(entry, **{key: value})}
                self.assertFalse(has_existing_file_review(root, self.path, candidate))
            data = root / self.path
            raw = data.read_bytes()
            changed = json.loads(raw)
            changed['links'][0]['private_note'] = 'synthetic'
            for payload in (raw + b' ', json.dumps(changed).encode()):
                data.write_bytes(payload)
                self.assertFalse(has_existing_file_review(root, self.path, reviews))
                candidate = {self.path: dict(entry, sha256=hashlib.sha256(payload).hexdigest())}
                self.assertFalse(has_existing_file_review(root, self.path, candidate))
            data.write_bytes(raw)
            (root / entry['evidence']).write_text('Replaced')
            self.assertFalse(has_existing_file_review(root, self.path, reviews))


if __name__ == '__main__':
    unittest.main()
