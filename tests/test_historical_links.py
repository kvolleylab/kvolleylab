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
        entry = read('scripts/quality_audit/public-review-manifest.json')['files'][path]
        data = read(path)
        self.assertEqual(len(data['rosters']), 18)
        self.assertEqual(sum(len(t['players']) for t in data['rosters'].values()), 284)
        # Prior approved content excluding only the two competition result sections.
        preserved = {k: v for k, v in data.items() if k not in {'standings', 'matches'}}
        raw = json.dumps(preserved, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),
                         '15b4c9c640eb908e7492348ae3c7c1ca2d5ad8a466d05f006d224ec630fbdf3a')
        self.assertEqual(entry['sha256'], hashlib.sha256((ROOT / path).read_bytes()).hexdigest())
        self.assertTrue((ROOT / entry['evidence']).is_file())
        manifest = read('scripts/quality_audit/public-review-manifest.json')['files']
        paths = [path, checks.CALENDAR, 'data/results/vnl-2026-men-set-scores.json']
        self.assertFalse(validate_changed(ROOT, paths, manifest))
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / path
            target.parent.mkdir(parents=True)
            target.write_bytes((ROOT / path).read_bytes() + b' ')
            self.assertEqual(validate_changed(temp, [path], manifest), [path])

    def test_historical_event_id_is_not_a_player_alias(self):
        domestic, overseas, events = map(read, (checks.UNIVERSITY, checks.INTERNATIONAL, checks.TIMELINE))
        overseas[0]['system']['legacy_player_id'] = domestic[0]['system']['player_id']
        with self.assertRaisesRegex(ValueError, 'LEGACY_ID'):
            checks.timeline(domestic, overseas, events)

    def test_reserve_cannot_be_promoted(self):
        domestic, overseas, events = map(read, (checks.UNIVERSITY, checks.INTERNATIONAL, checks.TIMELINE))
        reserve = next(p for p in overseas if p['volleyball']['entry_status'] == 'Reserve')
        reserve['volleyball']['entry_status'] = 'Active'
        with self.assertRaisesRegex(ValueError, 'EVENT_FIELDS'):
            checks.timeline(domestic, overseas, events)
