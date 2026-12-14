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
