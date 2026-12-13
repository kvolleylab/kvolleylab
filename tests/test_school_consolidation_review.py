"""Synthetic, non-network checks for the read-only projection."""
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import review_school_consolidation as review


def player(pid, name, comp):
    return [pid, name, '', 'M', 'KR', '2008-01-01', 'HS', 'School',
            1, 3, 'S', '', 180, 70, comp, [[comp, '', 'School', 1, 3, 'S', '', 180, 70, 1]]]


class Rehearsal(unittest.TestCase):
    def setUp(self):
        self.rows = [player('old', 'Alias', 'SP'), player('current', 'Name', 'IK'),
                     player('third', 'Other', 'SP')]
        self.pairs = [[1, 'School', '2008-01-01', 'current', 'Name', 'old', 'Alias', '', '통합완료']]
        self.logs = [[event, i, key, 'current', display, display, display, 'Name', 'ID/표준명 통합']
                     for i, (event, key, display) in enumerate([
                         ('춘계', 'old', 'Alias'), ('익산', 'current', 'Name'), ('CBS', 'current', 'Name')])]
        self.prior = {x[0]: dict(name=x[1], dob=x[5], reviewed=True) for x in self.rows}
        self.active = {'current': deepcopy(self.prior['current'])}

    def project(self):
        return review.rehearse(self.rows, self.pairs, self.logs, self.prior, self.active,
                                {'old', 'third'})

    def test_lossless_and_no_mutation_even_with_reused_ids(self):
        before = {k: deepcopy(getattr(self, k)) for k in ("rows", "prior", "active", "pairs", "logs")}
        result = self.project()
        self.assertEqual(result['mode'], 'REVIEW_ONLY')
        self.assertEqual(result['preserved_events'], 3)
        self.assertEqual(result['grouped_count'], 2)
        self.assertEqual(result['compact_name_changes'], 1)
        self.assertEqual(result['old_id_collisions'], 1)
        self.assertEqual(result['cbs_outside_scope'], 1)
        for key in ('rows', 'prior', 'active', 'pairs', 'logs'):
            self.assertEqual(getattr(self, key), before[key])

    def test_duplicate_pairs(self):
        self.pairs *= 2
        with self.assertRaisesRegex(ValueError, 'AMBIGUOUS_PAIR'):
            self.project()

    def test_changed_identity(self):
        self.active['current']['dob'] = '2008-01-02'
        with self.assertRaisesRegex(ValueError, 'IDENTITY'):
            self.project()

    def test_missing_history_evidence(self):
        self.logs.pop(0)
        with self.assertRaisesRegex(ValueError, 'EVENT_LOG'):
            self.project()

    def test_ambiguous_event(self):
        self.rows[0][-1] *= 2
        with self.assertRaisesRegex(ValueError, 'EVENT_LOG'):
            self.project()

    def test_changed_input_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder) / 'unreviewed.xlsx'
            src.write_bytes(b'synthetic')
            with self.assertRaisesRegex(ValueError, 'SNAPSHOT_CHANGED'):
                review.read_snapshot(src, 'merge')
