"""Independent evidence checks. No production approval or credentials."""
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import review_legacy_evidence as evidence


class LegacyCoverage(unittest.TestCase):
    def test_nested_entries_and_empty_id_stay_visible(self):
        data = [{'playerId': None, 'nested': [{'player_id': ''}, {'player_id': 'a'}]},
                {'playerId': 'a', 'access_level': 'PUBLIC'}]
        self.assertEqual(len(list(evidence.objects(data))), 3)

    def test_no_unmatched_lookup_identity(self):
        self.assertEqual(evidence.alias_review(ROOT), (470, 497, 442, 6))

    def test_pending_snapshot(self):
        self.assertEqual(evidence.report(ROOT),
                         (ROOT / 'docs/quality-audit/LEGACY_INVENTORY_20261215.md').read_text(encoding='utf-8'))

    def test_country_tables_without_private_estimates(self):
        countries = {p.name: p.read_text(encoding='utf-8') for p in ROOT.glob('*.html')
                     if 'assets/js/player-linker.js' in p.read_text(encoding='utf-8')}
        self.assertGreaterEqual(len(countries), 18)
        for page, markup in countries.items():
            with self.subTest(page=page):
                self.assertNotRegex(markup, r'(?i)예상\s*연봉|US\$\s*\d|USD\s*[\d,]+')
        for page, width, sizes in [('japan.html', 6, [14, 2]), ('canada.html', 8, [14, 1])]:
            tables = re.findall(r'<table\b.*?</table>', countries[page], re.S)
            self.assertEqual(len(tables), 2)
            for table, size in zip(tables, sizes):
                self.assertEqual(table.count('<th>'), width)
                body = table.split('<tbody>')[1]
                rows = re.findall(r'<tr\b.*?</tr>', body, re.S)
                self.assertEqual(len(rows), size)
                for row in rows:
                    self.assertEqual(len(re.findall(r'<td\b', row)), width)
                    self.assertIn('href=', row)

class UniversitySnapshotReview(unittest.TestCase):
    def test_only_approved_university_master(self):
        from quality_audit.legacy_publication_v2 import UNIVERSITY_REVIEW
        path = evidence.UNIVERSITY
        self.assertEqual(set(UNIVERSITY_REVIEW), {path})
        self.assertEqual(UNIVERSITY_REVIEW[path]['sha256'],
                         '9475d8c02e22b8a7988629a480d5d125f1506082801d5ac0fd40bef671284ac2')
        scan, legacy = evidence.security(ROOT, [path])
        self.assertEqual((scan['outcome'], legacy['outcome'], legacy['count']), ('PASS', 'PASS', 229))
        pending = {r[0]: r[1] for r in evidence.inventory(ROOT)}
        self.assertEqual((len(pending), sum(pending.values())), (67, 4286))
        self.assertEqual(pending['data/competitions/university-league-men-2026/rosters.json'], 229)
        self.assertEqual(pending[evidence.INDEX], 939)
        self.assertEqual(pending[evidence.TIMELINE], 450)

    def test_data_evidence_and_review_changes_cannot_inherit_approval(self):
        import tempfile
        import hashlib
        path = evidence.UNIVERSITY
        reviews = evidence.load_existing_reviews(ROOT)
        entry = reviews[path]
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in (path, entry['evidence']):
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes((ROOT / name).read_bytes())

            def approved():
                return evidence.has_existing_file_review(root, path, reviews)

            self.assertTrue(approved())
            for key in entry:
                old = entry[key]
                entry[key] = ['different'] if isinstance(old, list) else 'different'
                self.assertFalse(approved(), key)
                entry[key] = old
            doc = root / entry['evidence']
            original = doc.read_bytes()
            doc.write_bytes(original + b' ')
            self.assertFalse(approved())
            doc.write_bytes(original)
            self.assertTrue(approved())
            file = root / path
            file.write_bytes(file.read_bytes() + b' ')
            self.assertFalse(approved())
            entry['sha256'] = hashlib.sha256(file.read_bytes()).hexdigest()
            self.assertFalse(approved())


class UniversityRosterChangeReview(unittest.TestCase):
    def test_name_correction_is_exact_and_does_not_grant_full_publication(self):
        import hashlib
        import tempfile
        from quality_audit.export_gate import validate_changed
        key = 'data/competitions/university-league-men-2026/rosters.json'
        reviews = evidence.load_existing_reviews(ROOT)
        raw = (ROOT / key).read_bytes()
        self.assertEqual(validate_changed(ROOT, [key], reviews), [])
        self.assertFalse(evidence.has_existing_file_review(ROOT, key, reviews))
        self.assertTrue((ROOT / reviews[key]['evidence']).is_file())
        prior = raw
        for name, old in [('박경빈', '박건빈'), ('신준우', '신주우')]:
            self.assertEqual(prior.count(name.encode()), 2)
            prior = prior.replace(name.encode(), old.encode())
        self.assertEqual(hashlib.sha256(prior).hexdigest(),
                         '16095472c6849e338d47fef90a7811c0e82835969654bb9317b63b3cd7313474')
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / key
            target.parent.mkdir(parents=True)
            for unapproved in (prior, raw + b' '):
                target.write_bytes(unapproved)
                self.assertEqual(validate_changed(directory, [key], reviews), [key])
