import unittest
from scripts.directory_boundary import violations, MASTER


class Boundary(unittest.TestCase):
    def test_copies_and_new_readers(self):
        base = ({'original': 'prior'}, {'original'}, {('old.js', b'players.json')})
        after = ({'original': 'new', 'copy': 'prior', 'another': 'new'}, {'original'},
                 {('old.js', b'players.json'), ('new.js', b'players.json')})
        self.assertEqual(violations(base,after),({'copy','another'},{('new.js',b'players.json')}))
        self.assertEqual(violations(base,base),(set(),set()))
        self.assertEqual(violations(base,({},set(),set())),(set(),set()))

    def test_legacy_url(self):
        self.assertTrue(MASTER.search(b'./data/master/player_master_international_v1.json?v=2'))
        self.assertFalse(MASTER.search(b'/functions/v1/player-directory'))
