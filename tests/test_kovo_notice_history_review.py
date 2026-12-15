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



class FollowUp(unittest.TestCase):
    def test_listing_must_extend_before_cutoff_without_gaps(self):
        start = review.datetime.fromisoformat('2026-10-30').date()
        rows = [dict(id=i, createdAt=f'2026-10-{31-i}') for i in range(3)]
        payload = dict(page=dict(number=0, size=100, totalElements=3), content=rows)
        self.assertEqual(len(review.window(payload, start)), 2)
        for bad in (rows[:2], rows[::-1], [rows[0], rows[0], rows[2]],
                    [*rows[:2], dict(id=4, createdAt='2026-10-30')]):
            with self.assertRaises(review.ReviewHold):
                review.window(dict(payload, content=bad), start)

    def test_mention_in_title_or_split_across_elements_requires_review(self):
        names = {'가나다': ('A', 'FREE', 1)}
        sources = {1: dict(published_at='2026-10-30')}
        def inspect(title, body):
            review.inspect_text(dict(id=2, createdAt='2026-11-02',
                                     titles=[dict(languageCode='ko', title=title)],
                                     bodies=[dict(languageCode='ko', body=body)]), names, sources)
        inspect('등록', '다른 선수')
        for pair in [('가 나 다', '등록'), ('등록', '가<b>나</b>&nbsp;다'), ('등록', '<p></p>')]:
            with self.assertRaises(review.ReviewHold):
                inspect(*pair)

    def test_all_clubs_checked_for_new_registration_by_key_or_name(self):
        codes = sorted(review.MEN_CODES)
        teams = {c: str(1000+i) for i, c in enumerate(codes)}
        names = {'가나다': (codes[0], 'FREE', 1)}
        player = dict(name='가나다', teamCode=teams[codes[0]], status=['FREE'], playerCode='0000100')
        clubs = {c: [dict(teamCode=teams[c], visible=True, isTemp=False, status=['REGISTER'],
                          playerCode=f'{i+1:07d}', backNumber=1, name='다른선수', position='OH')]
                 for i, c in enumerate(codes)}
        def inspect(rows):
            return review.active_check(names, teams, [player], rows)
        self.assertEqual(inspect(clubs), 7)
        with self.assertRaises(review.ReviewHold):
            inspect({c: clubs[c] for c in codes[1:]})
        for change in (dict(name='가 나 다'), dict(playerCode='0000100'), dict(playerCode='0000001')):
            with self.assertRaises(review.ReviewHold):
                inspect({**clubs, codes[-1]: [dict(clubs[codes[-1]][0], **change)]})


    def test_live_window_change_cannot_be_reported_as_stable(self):
        from unittest.mock import patch
        originals = [n for n in review.read(review.NOTICES + 'index.json')['notices']
                     if n['id'] in review.PINS]
        rows = [dict(id=n['id'], createdAt=n['published_at']) for n in originals]
        rows.append(dict(id=1, createdAt='2026-10-01'))
        listing = dict(page=dict(number=0, size=100, totalElements=len(rows)), content=rows)

        def simulate(last):
            pages = iter([listing, last])
            def fetch(url):
                return next(pages) if url == review.LISTING else []
            with patch.object(review, 'inspect_text'), patch.object(review, 'active_check', return_value=149):
                return review.follow_up(fetch, lambda number: next(r for r in rows if r['id'] == number))

        result = simulate(listing)
        self.assertEqual((result['review'], result['players'], result['history']), ('HOLD', 9, 'NOT_RUN'))
        with self.assertRaisesRegex(review.ReviewHold, 'listing_changed'):
            simulate(dict(listing, page=dict(listing['page'], totalElements=100)))


if __name__ == '__main__':
    unittest.main()
