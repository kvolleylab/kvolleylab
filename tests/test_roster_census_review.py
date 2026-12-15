import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from review_roster_census import breakdown, check_retired


class OfflineCensus(unittest.TestCase):
    def test_equal_missing_count_cannot_hide_different_ids(self):
        school = [dict(id=n) for n in range(66)]
        active = school[:33]
        pairs = [(None, None, None, n, None, n + 33) for n in range(33)]
        self.assertEqual(check_retired(school, active, pairs), 33)
        for bad in (school[:-1] + [dict(id=99)], school[1:],
                    school + [dict(id=100)]):
            with self.assertRaises(ValueError):
                check_retired(bad, active, pairs)

    def test_no_borrowing_or_deduplication(self):
        identity = dict(id='KVL-P-000001', name='테스트', dob='2000-01-01', reviewed=True)
        sources = {'common': dict(rows=[identity], unresolved_rows=0),
                   'national': dict(rows=[dict(identity, name='별개')], unresolved_rows=0)}
        rows = [dict(identity, source='common')]*2 + [
            dict(identity, source='national', name='별개'),
            dict(identity, source='international', id='KVL-I-000001')]
        actual = breakdown(rows, sources)
        self.assertEqual(actual['common']['matched'], 2)
        self.assertEqual(actual['national']['conflicts'], 1)
        self.assertEqual(actual['international'], dict(total=1, unavailable=1))
