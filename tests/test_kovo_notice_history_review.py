"""Synthetic history checks and redacted pending-notice contract tests."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import kovo_notice_history_review as review


class PendingNotices(unittest.TestCase):
    def setUp(self):
        self.names = {'선수': ('T', 'FREE', 158318)}
        self.correction = dict(team='T', name='선수', old_id='old', new_id='new')

    def sample(self, pid):
        return {'T': {'players': [dict(name='선수', playerId=pid, number=1, position='L')]}}

    def test_only_reviewed_migration_applies_to_prior_rows(self):
        result = review.collect_history(self.names, [self.sample('new'), self.sample('old'),
                                        self.sample(None)], [self.correction])
        self.assertEqual(result, (3, {'선수'}, {'선수'}, 1))
        for current, past in [('new','different'), ('old','new')]:
            with self.assertRaises(review.ReviewHold):
                review.collect_history(self.names, [self.sample(current), self.sample(past)], [self.correction])
        with self.assertRaises(review.ReviewHold):
            review.collect_history(self.names, [self.sample('new'), self.sample('old')], [])

    def test_two_people_cannot_share_a_key(self):
        names = {**self.names, '다른선수': ('T', 'FREE', 158318)}
        snapshot = self.sample('new')
        snapshot['T']['players'].append(dict(name='다른선수', playerId='new'))
        with self.assertRaisesRegex(review.ReviewHold, 'conflicting_id'):
            review.collect_history(names, [snapshot], [])

    def test_no_inference_from_absence_or_new_registration(self):
        row = dict(name='선수', teamCode='1000', status=['FREE'], playerCode='1', position='L', backNumber=1)
        def check(directory, numbers, has_history=True):
            return review.compare(self.names, self.sample('new'), {'T': {'numbers': numbers}},
                                  directory, {'T': '1000'}, {'선수'} if has_history else set())
        self.assertEqual(check([row], [2]), 1)
        for directory, numbers in [([], []), ([row, row], []), ([dict(row, status=['REGISTER'])], []),
                                   ([row], [1]), ([dict(row, position='S')], [])]:
            with self.assertRaises(review.ReviewHold):
                check(directory, numbers)
        with self.assertRaises(review.ReviewHold):
            check([row], [], False)

    def test_new_row_prevents_historical_absence_claim(self):
        names = {'선수': ('T', 'FREE', 158323)}
        rows = [dict(name='선수', teamCode='1000', status=['FREE'], playerCode='1', backNumber=0)]
        empty = {'T': {'players': []}}
        self.assertEqual(review.compare(names, empty, {}, rows, {'T': '1000'}, set()), 0)
        with self.assertRaises(review.ReviewHold):
            review.compare(names, empty, {}, rows, {'T': '1000'}, {'선수'})
        with self.assertRaises(review.ReviewHold):
            review.compare(names, self.sample('new'), {}, rows, {'T': '1000'}, set())

    def test_revision_or_approval_invalidates_pending_snapshot(self):
        notices = review.read(review.NOTICES + 'index.json')['notices']
        queue = review.read(review.NOTICES + 'roster_review_queue.json')['blocked_events']
        candidates = review.read('data/player-updates/official_candidates.json')['candidates']
        self.assertEqual(len(review.cases(notices, queue, candidates)), 9)
        row = next(r for r in candidates if r['source_url'].endswith('/160592'))
        original = row.copy()
        for key, value in [('review_status', 'VERIFIED'), ('source_body_sha256', '0'*64),
                           ('name_as_published', 'changed')]:
            row[key] = value
            with self.assertRaises(review.ReviewHold):
                review.cases(notices, queue, candidates)
            row.update(original)


if __name__ == '__main__':
    unittest.main()
