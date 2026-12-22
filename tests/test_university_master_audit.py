import json
import tempfile
import unittest
from pathlib import Path

from scripts import audit_university_player_master as audit


class UniversityAudit(unittest.TestCase):
    def setUp(self):
        self.rows = json.loads((audit.ROOT / audit.CURRENT).read_bytes())

    def test_proposals_never_increase_player_count(self):
        result = audit.audit(audit.ROOT)
        self.assertEqual((result['player_count'], result['schools'], result['archives_checked']), (229, 15, 2))
        self.assertNotIn('proposal_review_only', result)
        self.assertFalse((audit.ROOT / audit.PROPOSAL).exists())
        with tempfile.TemporaryDirectory() as temp, self.assertRaises(FileNotFoundError):
            audit.audit(audit.ROOT, private_root=Path(temp))

    def test_private_digest_required(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / audit.PROPOSAL
            path.parent.mkdir(parents=True)
            path.write_bytes(b'[]')
            with self.assertRaisesRegex(ValueError, 'Changed snapshot'):
                audit.audit(audit.ROOT, private_root=Path(temp))

    def test_incomplete_and_duplicate_ids(self):
        for rows in [self.rows[:127], self.rows[:-1] + self.rows[:1]]:
            with self.assertRaises(ValueError):
                audit.check_current(rows)

    def test_no_provisional_master_or_wrong_school(self):
        row = self.rows[0]
        for parent, key, changed in [
                ('system', 'id_status', 'proposed'), ('identity', 'birth_date', ''),
                ('current_roster', 'school_name', '성균관대학교'),
                ('current_roster', 'school_code', 'SKKU'),
                ('current_roster', 'jersey_number', self.rows[1]['current_roster']['jersey_number'])]:
            original = row[parent][key]
            row[parent][key] = changed
            with self.subTest(key=key), self.assertRaises(ValueError):
                audit.check_current(self.rows)
            row[parent][key] = original

    def test_archive_changes_fail(self):
        with tempfile.TemporaryDirectory() as temp:
            for path, digest in audit.ARCHIVES.items():
                file = Path(temp) / path
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes((audit.ROOT / path).read_bytes() + b' ')
                with self.assertRaises(ValueError):
                    audit.checked_file(Path(temp), path, digest)

    def test_proposed_id_cannot_claim_permanent_status(self):
        rows = [dict(system=dict(player_id=f'KVL-P-{i:06d}', status='pending_review',
                                 data_confidence='unreviewed', id_status='proposed'))
                for i in range(17, 224)]
        rows[0]['system']['id_status'] = 'permanent'
        with self.assertRaises(ValueError):
            audit.compare_proposal(self.rows, rows)
