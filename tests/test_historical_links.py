"""Reproduce cross-file checks using the checked-out development data only."""
import hashlib
import json
from pathlib import Path
import sys
import unittest
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import check_historical_links as checks
from quality_audit.legacy_publication_v2 import has_existing_file_review, load_existing_reviews
from quality_audit.export_gate import validate_changed


def read(rel):
    return json.loads((ROOT / rel).read_bytes())


class HistoricalLinks(unittest.TestCase):
    def test_snapshot(self):
        checks.run('timeline')
        checks.run('schedule')

    def test_reject_timeline_mismatch(self):
        domestic, overseas, events = map(read, (checks.UNIVERSITY, checks.INTERNATIONAL, checks.TIMELINE))
        with self.assertRaisesRegex(ValueError, 'DUPLICATE'):
            checks.timeline(domestic, overseas, events + events[:1])
        with self.assertRaisesRegex(ValueError, 'COVERAGE'):
            checks.timeline(domestic, overseas, events[1:])
        events[0]['events'][0]['source_ids'] = ['different']
        with self.assertRaisesRegex(ValueError, 'SOURCE_LINK'):
            checks.timeline(domestic, overseas, events)

    def test_no_fuzzy_school_matching(self):
        domestic, overseas, events = map(read, (checks.UNIVERSITY, checks.INTERNATIONAL, checks.TIMELINE))
        target = next(e for e in events if e['events'][0]['organization'] == '목포대학교')
        target['events'][0]['organization'] = '목포대'
        with self.assertRaisesRegex(ValueError, 'SCHOOL_LINK'):
            checks.timeline(domestic, overseas, events)

    def test_calendar_reject_shift_truncation_and_stale_result(self):
        ui = [(ROOT / p).read_text(encoding='utf-8') for p in ('vnl.html', 'schedules.html',
            'assets/js/schedules-router.js', 'assets/js/schedules-v3.js', 'assets/js/schedules-hub-controls.js')]
        fixtures = read('data/competitions/vnl-men-2026/data.json')['matches']
        data = read(checks.CALENDAR)
        rows = data['matches']
        with self.assertRaisesRegex(ValueError, 'CALENDAR_SCOPE'):
            checks.schedule(*ui, {**data, 'matches': rows[:-8]}, fixtures)
        with self.assertRaisesRegex(ValueError, 'CALENDAR_LINK'):
            checks.schedule(*ui, {**data, 'matches': rows[:-2] + rows[-2:][::-1]}, fixtures)
        rows[-1][5] = '0-0'
        with self.assertRaisesRegex(ValueError, 'RESULT_LINK'):
            checks.schedule(*ui, data, fixtures)

    def test_no_legacy_publish(self):
        for workflow, mode in [('build-player-timeline', 'timeline'), ('connect-vnl-schedules', 'schedule')]:
            source = (ROOT / f'.github/workflows/{workflow}-v1.yml').read_text(encoding='utf-8')
            self.assertIn('contents: read', source)
            self.assertIn('persist-credentials: false', source)
            self.assertNotRegex(source, r'write|push:|git |pull_request_target|secrets\.')
            self.assertEqual([line.strip() for line in source.splitlines() if 'run:' in line],
                             [f'run: python -I -B scripts/check_historical_links.py {mode}'])

    def test_vnl_exact_approved_content_and_evidence(self):
        path = 'data/competitions/vnl-men-2026/data.json'
        entry = load_existing_reviews(ROOT)[path]
        data = read(path)
        self.assertEqual(len(data['rosters']), 18)
        self.assertEqual(sum(len(t['players']) for t in data['rosters'].values()), 284)
        # Prior approved content excluding only the two competition result sections.
        preserved = {k: v for k, v in data.items() if k not in {'standings', 'matches'}}
        raw = json.dumps(preserved, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),
                         '15b4c9c640eb908e7492348ae3c7c1ca2d5ad8a466d05f006d224ec630fbdf3a')
        with tempfile.TemporaryDirectory() as temp:
            for rel in (path, entry['evidence']):
                target = Path(temp) / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes((ROOT / rel).read_bytes())
            def valid(candidate):
                return has_existing_file_review(temp, path, {path: candidate})
            self.assertTrue(valid(entry))
            self.assertFalse(valid(dict(entry, source_ids=entry['source_ids'][:-1])))
            target.write_bytes(target.read_bytes() + b' ')
            self.assertFalse(valid(entry))
            target.write_bytes((ROOT / entry['evidence']).read_bytes())
            data['matches'][0]['time'] = '00:01'
            changed = json.dumps(data).encode()
            (Path(temp) / path).write_bytes(changed)
            self.assertFalse(valid(entry))
            self.assertFalse(valid(dict(entry, sha256=hashlib.sha256(changed).hexdigest())))

    def test_public_club_view_exact_bytes_only(self):
        path = 'data/team-rosters/v-league/club-view-2026-27.json'
        manifest = read('scripts/quality_audit/public-review-manifest.json')['files']
        self.assertFalse(validate_changed(ROOT, [path], manifest))
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / path
            target.parent.mkdir(parents=True)
            target.write_bytes((ROOT / path).read_bytes() + b' ')
            self.assertEqual(validate_changed(temp, [path], manifest), [path])


if __name__ == '__main__':
    unittest.main()
