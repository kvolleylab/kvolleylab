"""Use copies of the reviewed registrations. No production or fixture writes."""
import json
import unittest
from pathlib import Path

from scripts.verify_university_registration import verify

DATA = Path(__file__).resolve().parents[1] / 'data'


def read(path):
    return json.loads((DATA / path).read_text(encoding='utf-8'))


class RegistrationChecks(unittest.TestCase):
    def setUp(self):
        self.master = read('master/player_master.json')
        self.site = read('master/player_master_229_v2.json')
        self.batch = read('seed/player_master_registration_batch_kyungil_2026_v1.json')

    def replay(self):
        return verify('kyungil', self.master, self.site, self.batch)

    def test_repeat_without_changes(self):
        before = json.dumps([self.master, self.site, self.batch])
        for _ in range(2):
            self.assertEqual(self.replay(), 17)
            self.assertEqual(verify('skku', self.master, self.site,
                                    read('seed/player_master_registration_batch_skku_2026_v1.json')), 16)
        self.assertEqual(before, json.dumps([self.master, self.site, self.batch]))

    def test_duplicate(self):
        self.master[79] = self.master[78]
        self.assertRaises(ValueError, self.replay)

    def test_missing_seed(self):
        self.batch.pop()
        self.assertRaises(ValueError, self.replay)

    def test_wrong_source(self):
        self.batch[0]['source_ids'] = ['SRC-DOM-UNIV-2026-KYUNGIL-999']
        self.assertRaises(ValueError, self.replay)

    def test_school_change(self):
        self.site[78]['current_roster']['school_name'] = 'other'
        self.assertRaises(ValueError, self.replay)

    def test_pre_correction_name(self):
        self.master[82]['identity']['name_ko'] = self.batch[4]['identity']['name_ko'] = '문민혁'
        self.assertRaises(ValueError, self.replay)

    def test_unverified_weight(self):
        self.site[87]['physical']['weight_kg'] = 130
        self.assertRaises(ValueError, self.replay)

    def test_unreviewed(self):
        self.batch[1]['system']['data_confidence'] = 'draft'
        self.assertRaises(ValueError, self.replay)

    def test_skku_birth_date_conflict(self):
        self.master[16]['identity']['birth_date'] = None
        with self.assertRaises(ValueError):
            verify('skku', self.master, self.site, read('seed/player_master_registration_batch_skku_2026_v1.json'))
