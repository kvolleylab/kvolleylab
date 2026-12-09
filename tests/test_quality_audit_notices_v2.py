"""A reviewed notice ID does not prove its event is in the published snapshot."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from scripts.quality_audit.runner import notices


QUEUE = 'data/kovo/official-notices/2026-27/roster_review_queue.json'
INDEX = 'data/kovo/official-notices/2026-27/index.json'
REVIEW = 'data/sources/v-league-2026-27/roster-audit.json'
DATA = 'data/competitions/v-league-men-2026-27/data.json'
ROSTER = 'data/competitions/v-league-men-2026-27/rosters.json'
URL = 'https://kovo.co.kr/news/official-notices/12345'


def fixture():
    event = dict(event_id='12345-01', notice_id=12345, kind='other_player_notice',
                 name='가 나', source_url=URL)
    original_event = dict(event_id='12345-01', notice_id=12345, kind='other_player_notice',
                          player_name='가 나', source_url=URL, gender='남', season='2026-27',
                          effective_date='2026-10-27', effective_date_basis='notice_date_fallback',
                          position='아웃사이드히터', jersey_number='13')
    original = dict(id=12345, source_url=URL, team='가상 구단', gender='남',
                    kind='other_player_notice', title='가상 구단 병역의무선수 만료 공시',
                    published_at='2026-10-27T12:00:00', html_sha256='a' * 64,
                    events=[original_event])
    review = dict(noticeId=12345, sourceUrl=URL, team='가상 구단', playerName='가나',
                  title=original['title'], publishedAt=original['published_at'], textSha256='b' * 64,
                  action='military-return-registration', number=13, position='OH',
                  effectiveDate='2026-10-27')
    player = dict(name='가나', number=13, position='OH', playerId='SYNTHETIC-ID',
                  sourceId='SYNTHETIC-REVIEW', registrationSource=URL, lastChangeSource=URL,
                  registrationDate='2026-10-27', recordStatus='review-hold')
    return {
        QUEUE: {'blocked_events': [event]}, INDEX: {'notices': [original]},
        REVIEW: {'sourceId': 'SYNTHETIC-REVIEW', 'supplementalChanges': [review]},
        DATA: {'participants': [{'code': 'SYN', 'name': '가상 구단'}]},
        ROSTER: {'SYN': {'sourceId': 'SYNTHETIC-REVIEW', 'players': [player]}},
    }


class NoticeApplicationEvidence(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.files = fixture()

    def inspect(self):
        for relative, value in self.files.items():
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(value, ensure_ascii=False))
        return notices(self.root)

    def blocked(self):
        result = self.inspect()
        self.assertEqual(result['outcome'], 'NOT VERIFIED')
        self.assertEqual(result['count'], 1)
        self.assertTrue(result['findings'])

    def test_exact_source_linked_event_can_be_applied_without_promoting_record_state(self):
        before = deepcopy(self.files)
        result = self.inspect()
        self.assertEqual(result['outcome'], 'PASS')
        self.assertEqual(result['count'], 1)
        self.assertEqual(result['covered_entities'], ['12345-01'])
        self.assertEqual(self.files, before)
        self.assertEqual(json.loads((self.root / ROSTER).read_text()), before[ROSTER])
        self.assertEqual(before[ROSTER]['SYN']['players'][0]['recordStatus'], 'review-hold')

    def test_supplemental_id_without_exact_current_fields_is_not_resolution(self):
        for field, value in [('position', 'MB'), ('number', 12), ('number', True),
                             ('registrationDate', '2026-10-28'), ('sourceId', 'OTHER'),
                             ('playerId', ''), ('name', '다른 선수'),
                             ('lastChangeSource', URL + '0'), ('registrationSource', URL + '0')]:
            with self.subTest(field=field):
                self.files = fixture()
                self.files[ROSTER]['SYN']['players'][0][field] = value
                self.blocked()

    def test_missing_provenance_never_becomes_name_only_matching(self):
        for field in ['sourceId', 'lastChangeSource', 'registrationSource', 'registrationDate', 'playerId']:
            with self.subTest(field=field):
                self.files = fixture()
                del self.files[ROSTER]['SYN']['players'][0][field]
                self.blocked()

    def test_duplicate_review_original_event_or_roster_identity_is_ambiguous(self):
        for source in ['review', 'original', 'event', 'player', 'team']:
            with self.subTest(source=source):
                self.files = fixture()
                rows = {'review': self.files[REVIEW]['supplementalChanges'],
                        'original': self.files[INDEX]['notices'],
                        'event': self.files[INDEX]['notices'][0]['events'],
                        'player': self.files[ROSTER]['SYN']['players'],
                        'team': self.files[DATA]['participants']}[source]
                rows.append(deepcopy(rows[0]))
                self.blocked()

    def test_duplicate_queue_ids_or_malformed_collections_fail_closed(self):
        self.files[QUEUE]['blocked_events'] *= 2
        result = self.inspect()
        self.assertEqual(result['outcome'], 'NOT VERIFIED')
        self.assertEqual(result['count'], 2)
        self.assertEqual(result['findings'][0]['rule'], 'NOTICE_INPUT_CONTRACT')
        for path, key, value in [(QUEUE, 'blocked_events', None), (REVIEW, 'supplementalChanges', {}),
                                 (INDEX, 'notices', [None])]:
            with self.subTest(path=path):
                self.files = fixture()
                self.files[path][key] = value
                self.assertEqual(self.inspect()['outcome'], 'NOT VERIFIED')

    def test_original_and_review_provenance_must_match(self):
        for field, value in [('team', '다른 구단'), ('playerName', '다른 선수'),
                             ('sourceUrl', 'https://example.org/12345'), ('textSha256', None),
                             ('publishedAt', '2026-11-01'), ('title', '다른 공시'),
                             ('effectiveDate', '2026-10-28'), ('effectiveDate', '2026-02-30')]:
            with self.subTest(field=field):
                self.files = fixture()
                self.files[REVIEW]['supplementalChanges'][0][field] = value
                self.blocked()

    def test_original_event_kind_source_date_and_player_must_match(self):
        for field, value in [('kind', 'free_agent'), ('source_url', URL + '0'),
                             ('notice_id', 54321), ('player_name', '다른 선수'), ('gender', '여'),
                             ('season', '2025-26'), ('effective_date', '2026-10-28'),
                             ('position', '세터'), ('jersey_number', '2')]:
            with self.subTest(field=field):
                self.files = fixture()
                self.files[INDEX]['notices'][0]['events'][0][field] = value
                self.blocked()

    def test_different_team_or_missing_player_cannot_resolve(self):
        self.files[DATA]['participants'][0]['name'] = '다른 구단'
        self.blocked()
        self.files = fixture()
        self.files[DATA]['participants'].append({'code': 'SYN', 'name': '다른 구단'})
        self.blocked()
        self.files = fixture()
        self.files[ROSTER]['SYN']['players'] = []
        self.blocked()

    def test_unrecognized_and_free_agent_actions_are_conservative(self):
        for action in ['free-agent', 'transfer', None, 'unrecognized']:
            with self.subTest(action=action):
                self.files = fixture()
                self.files[REVIEW]['supplementalChanges'][0]['action'] = action
                self.blocked()

    def test_missing_or_invalid_input_files_do_not_pass(self):
        self.inspect()
        for relative in [QUEUE, REVIEW, INDEX, ROSTER, DATA]:
            with self.subTest(path=relative):
                path = self.root / relative
                before = path.read_bytes()
                path.unlink()
                self.assertEqual(notices(self.root)['outcome'], 'NOT VERIFIED')
                path.write_text('invalid JSON')
                self.assertEqual(notices(self.root)['outcome'], 'NOT VERIFIED')
                path.write_bytes(before)

    def test_position_change_requires_source_link_and_current_position(self):
        self.files[QUEUE]['blocked_events'][0]['kind'] = 'position_change'
        original = self.files[INDEX]['notices'][0]
        original['kind'] = 'position_change'
        original['events'][0].update(kind='position_change', new_position='미들블로커')
        review = self.files[REVIEW]['supplementalChanges'][0]
        review.update(action='position-change', position='MB')
        self.blocked()  # Reviewed ID exists, but the old OH value remains.
        self.files[ROSTER]['SYN']['players'][0]['position'] = 'MB'
        self.assertEqual(self.inspect()['outcome'], 'PASS')

    def test_repository_covers_entire_growing_queue_and_retains_original_candidates(self):
        root = Path(__file__).resolve().parents[1]
        events = json.loads((root / QUEUE).read_text())['blocked_events']
        expected_ids = {event['event_id'] for event in events}
        # The official collector can append candidates. Preserve the original
        # ten and require exact coverage of every current ID, rather than cap
        # inspection at the November 30 queue length.
        original_ids = {
            '157686-01', '158242-01', '158318-01', '158323-01', '158486-01',
            '158551-01', '159303-01', '159395-01', '159741-01', '159851-01',
        }
        projection = json.loads((root / 'data/kovo/official-notices/2026-27/roster_projection.json').read_text())
        applied = set(projection['audit']['applied_event_ids'])
        self.assertLessEqual(original_ids, expected_ids | applied)
        self.assertIn('157686-01', applied)
        correction = next(p for p in projection['active_players'] if p['name'] == '김영태')
        self.assertEqual(correction['position'], '미들블로커')
        self.assertEqual(correction['position_change_evidence']['event_id'], '157686-01')
        self.assertEqual(len(expected_ids), len(events))
        result = notices(root)
        self.assertEqual(result['outcome'], 'NOT VERIFIED')
        self.assertEqual(result['count'], len(events))
        unresolved = {item['entity'] for item in result['findings']}
        # Only this source-linked event has independently reviewed application
        # evidence. New candidates must remain unresolved until such evidence
        # is separately reviewed; queue growth is never an automatic PASS.
        self.assertEqual(unresolved, expected_ids - {'158242-01'})
        self.assertEqual(len(result['findings']), len(unresolved))
        self.assertNotIn('157686-01', unresolved)
        self.assertNotIn('158242-01', unresolved)
        self.assertEqual(result['covered_entities'], sorted(expected_ids))


if __name__ == '__main__':
    unittest.main()
