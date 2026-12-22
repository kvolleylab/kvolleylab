import unittest
from scripts.check_source_boundary import blocked, RETIRED
from unittest.mock import patch
from hashlib import sha256


class SourceBoundaryTests(unittest.TestCase):
    def test_excluded_paths(self):
        for name in RETIRED:
            self.assertTrue(blocked(name.upper(), b'changed'))
        self.assertTrue(blocked('private-source/roster.json', b'records'))
        self.assertTrue(blocked('backup/new-official-applicants.csv', b'new'))

    def test_renamed_inputs(self):
        with patch('scripts.check_source_boundary.DIGESTS', {sha256(b'test').hexdigest()}):
            self.assertTrue(blocked('assets/copied.txt', b'test'))
            self.assertFalse(blocked('data/matches/next.json', b'[]'))
