"""Offline full-season source acceptance; synthetic fixtures never certify live data."""
from copy import deepcopy
from datetime import date, timedelta
from itertools import combinations
import json
import unittest
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlsplit

from scripts.quality_audit import sources


class FullSeasonFixture:
    def __init__(self):
        self.pages, self.local, self.calls = {}, [], []
        for gender, label, prefix in [('MALE', 'men', '1'), ('FEMALE', 'women', '2')]:
            rows = []
            for round_number in range(1, 7):
                for home, away in combinations(range(1, 8), 2):
                    ordinal = len(rows) + 1
                    number = 2 * ordinal - (1 if gender == 'MALE' else 0)
                    day = (date(2026, 10, 31) + timedelta(days=ordinal - 1)).isoformat()
                    raw = self.raw('023', '201', gender, number, home, away, day,
                                   round_number=round_number, final=False)
                    rows.append(raw)
                    self.local.append(self.local_row(raw, f'VL2627-{prefix}-{ordinal:03}',
                        'v-league-2026-27', label, f'{round_number}라운드',
                        official_source_key=f'023:001:{gender}:{number}'))
            self.add_page('001', '023', '201', prefix, rows)
            cup_rows = {phase: [] for phase in ['212', '213', '214']}
            for ordinal in range(12):
                phase = '212' if ordinal < 9 else '213' if ordinal < 11 else '214'
                number = ordinal + (13 if gender == 'MALE' else 1)
                day = (19 if gender == 'MALE' else 11) + ordinal // 2 if ordinal < 9 else (
                    24 if gender == 'MALE' else 17) + (ordinal == 11)
                raw = self.raw('824', phase, gender, number, ordinal % 7 + 1,
                               (ordinal + 1) % 7 + 1, f'2026-10-{day:02}', final=True)
                cup_rows[phase].append(raw)
                stage = {'212': '조별리그', '213': '준결승', '214': '결승'}[phase]
                self.local.append(self.local_row(raw, f'KOVOCUP26-{number:02}',
                    'kovo-cup-2026', label, stage))
            for phase, records in cup_rows.items():
                self.add_page('002', '824', phase, prefix, records)

    @staticmethod
    def raw(season, phase, gender, number, home, away, day, *, round_number=1, final=False):
        prefix = '1' if gender == 'MALE' else '2'
        row = dict(seasonCode=season,
            seasonName='HK흥국금융 2026~2027 V-리그' if season == '023' else '2026 여수·NH농협컵 프로배구대회',
            leagueCode=phase, leagueName={'201': '정규리그', '212': '조별리그', '213': '준결승', '214': '결승전'}[phase],
            gender=prefix, gpart=phase, gnum=number, round=round_number,
            roundName=f'{round_number}라운드', gdate=day, gstime='14:00',
            getime='15:30' if final else '', hcode=f'{prefix}{home:03}', hsname=f'Team-{prefix}-{home}',
            acode=f'{prefix}{away:03}', asname=f'Team-{prefix}-{away}', place='Synthetic Arena',
            hspoint=3 if final else 0, aspoint=0, result='W' if final else '')
        for index in range(1, 6):
            row[f'hs{index}point'] = 25 if final and index <= 3 else 0
            row[f'as{index}point'] = 15 if final and index <= 3 else 0
        return row

    @staticmethod
    def local_row(raw, mid, season, gender, stage, **extras):
        return dict(id=mid, season_id=season, gender=gender, stage=stage,
            date=raw['gdate'], time=raw['gstime'], home_name=raw['hsname'], away_name=raw['asname'],
            status='final' if raw['getime'] else 'scheduled',
            score={'home': 3, 'away': 0, 'sets': [{'home': 25, 'away': 15} for _ in range(3)]}
                if raw['getime'] else None, **extras)

    def add_page(self, match_type, season, phase, gender, rows):
        self.pages[(match_type, season, phase, gender)] = {'result': {'status': 200},
            'payload': {'page': {'size': 200, 'number': 0, 'totalElements': len(rows), 'totalPages': 1},
                        'content': rows}}

    def __call__(self, url):
        self.calls.append(url)
        parsed, query = urlsplit(url), parse_qs(urlsplit(url).query)
        assert parsed.scheme == 'https' and parsed.hostname == 'user-api.kovo.co.kr'
        assert parsed.path == '/stat/game-schedule'
        assert set(query) == {'gcode', 'seasonCode', 'leagueCode', 'gender', 'page', 'size'}
        assert query['page'] == ['0'] and query['size'] == ['200']
        key = tuple(query[field][0] for field in ['gcode', 'seasonCode', 'leagueCode', 'gender'])
        if key not in self.pages:
            raise OSError('private-fixture-access-error-must-not-leak')
        return deepcopy(self.pages[key])

    @property
    def men_league(self):
        return self.pages[('001', '023', '201', '1')]

    @property
    def women_cup(self):
        return self.pages[('002', '824', '212', '2')]


class FullSeasonAcceptance(unittest.TestCase):
    def setUp(self):
        self.fixture = FullSeasonFixture()

    def result(self):
        return sources.fullseason_check(self.fixture.local, fetch=self.fixture)

    def unverified(self):
        result = self.result()
        self.assertEqual(result['id'], 'official:full-season')
        self.assertEqual(result['outcome'], 'NOT VERIFIED')
        self.assertFalse(result['complete'])
        return result

    def test_full_276_matches_and_eight_endpoints_pass_without_mutation(self):
        before = deepcopy((self.fixture.pages, self.fixture.local))
        result = self.result()
        self.assertEqual(result['id'], 'official:full-season')
        self.assertEqual(result['outcome'], 'PASS')
        self.assertTrue(result['complete'])
        self.assertEqual(result['count'], 276)
        self.assertEqual(len(self.fixture.calls), 8)
        self.assertEqual(len(set(self.fixture.calls)), 8)
        self.assertEqual(before, (self.fixture.pages, self.fixture.local))

    def test_url_helper_preserves_known_phase_and_gender_query(self):
        for gender, code in [('MALE', '1'), ('FEMALE', '2')]:
            url = sources.fullseason_url('002', '824', '213', gender)
            parsed, query = urlsplit(url), parse_qs(urlsplit(url).query)
            self.assertEqual(parsed.scheme, 'https')
            self.assertEqual(parsed.hostname, 'user-api.kovo.co.kr')
            self.assertEqual(parsed.path, '/stat/game-schedule')
            self.assertEqual(query, dict(gcode=['002'], seasonCode=['824'], leagueCode=['213'],
                                        gender=[code], page=['0'], size=['200']))

    def test_malformed_official_envelope_is_unverified(self):
        for mutation in [lambda e: e.update(result={'status': 403}),
                         lambda e: e.pop('result'),
                         lambda e: e.update(payload=None),
                         lambda e: e['payload'].update(content={})]:
            self.fixture = FullSeasonFixture()
            mutation(self.fixture.men_league)
            self.unverified()

    def test_incomplete_or_inconsistent_pagination_is_unverified(self):
        for field, value in [('number', 1), ('number', False), ('size', 0),
                             ('totalElements', 125), ('totalPages', 2)]:
            with self.subTest(field=field, value=value):
                self.fixture = FullSeasonFixture()
                self.fixture.men_league['payload']['page'][field] = value
                self.unverified()
        self.fixture = FullSeasonFixture()
        self.fixture.men_league['payload']['content'].pop()
        self.unverified()

    def test_missing_cup_phase_and_wrong_phase_count_are_unverified(self):
        del self.fixture.pages[('002', '824', '214', '2')]
        report = self.unverified()
        self.assertNotIn('private-fixture-access-error-must-not-leak', json.dumps(report))
        self.fixture = FullSeasonFixture()
        page = self.fixture.women_cup['payload']
        page['content'].pop()
        page['page']['totalElements'] = 8
        self.unverified()

    def test_duplicate_official_identity_is_unverified(self):
        for key in [('001', '023', '201', '1'), ('002', '824', '212', '2')]:
            self.fixture = FullSeasonFixture()
            records = self.fixture.pages[key]['payload']['content']
            records[1] = deepcopy(records[0])
            self.unverified()

    def test_wrong_official_season_gender_or_phase_is_unverified(self):
        for field, value in [('seasonCode', '022'), ('gender', '2'), ('gpart', '212'),
                             ('leagueCode', '214')]:
            with self.subTest(field=field):
                self.fixture = FullSeasonFixture()
                self.fixture.men_league['payload']['content'][0][field] = value
                self.unverified()

    def test_unknown_explicit_official_status_is_unverified(self):
        self.fixture.women_cup['payload']['content'][0]['status'] = 'SOMETHING_NEW'
        self.unverified()

    def test_final_points_missing_gapped_or_inconsistent_are_unverified(self):
        for mutate in [lambda row: row.pop('hs2point'),
                       lambda row: row.update(hs2point=0, as2point=0),
                       lambda row: row.update(hspoint=2),
                       lambda row: row.update(result='L'),
                       lambda row: row.update(hs1point=25, as1point=24),
                       lambda row: row.update(hs4point=25, as4point=15)]:
            self.fixture = FullSeasonFixture()
            mutate(self.fixture.women_cup['payload']['content'][0])
            self.unverified()

    def test_conflicting_local_final_score_is_confirmed_failure(self):
        local = next(row for row in self.fixture.local if row['season_id'] == 'kovo-cup-2026')
        local['score']['sets'][0]['away'] = 14
        result = self.result()
        self.assertEqual(result['outcome'], 'FAIL')
        self.assertTrue(result['complete'])
        self.assertIn('SOURCE_SCORE', [item['rule'] for item in result['findings']])

    def test_conflicting_local_date_is_failure_not_rematched(self):
        self.fixture.local[0]['date'] = '2026-10-30'
        result = self.result()
        self.assertEqual(result['outcome'], 'FAIL')
        self.assertIn('SOURCE_DATE', [item['rule'] for item in result['findings']])

    def test_conflicting_planned_time_for_scheduled_match_is_failure(self):
        self.fixture.local[0]['time'] = '13:00'
        result = self.result()
        self.assertEqual(result['outcome'], 'FAIL')
        self.assertIn('SOURCE_TIME', [item['rule'] for item in result['findings']])

    def test_final_actual_start_time_is_not_mistaken_for_planned_fixture_time(self):
        self.fixture.women_cup['payload']['content'][0]['gstime'] = '14:07'
        result = self.result()
        self.assertEqual(result['outcome'], 'PASS')
        self.assertEqual(result['final_time_semantics'], 'actual_start_not_planned_fixture_time')

    def test_missing_or_duplicate_local_source_key_cannot_fallback_to_names(self):
        for mutation in [lambda rows: rows[0].pop('official_source_key'),
                         lambda rows: rows[1].update(official_source_key=rows[0]['official_source_key'])]:
            self.fixture = FullSeasonFixture()
            mutation(self.fixture.local)
            self.unverified()

    def test_reordered_raw_official_rows_preserve_matching(self):
        for page in self.fixture.pages.values():
            page['payload']['content'].reverse()
        self.assertEqual(self.result()['outcome'], 'PASS')

    def test_published_source_key_maps_arbitrary_local_id_without_global_number_arithmetic(self):
        self.fixture.local[0]['id'] = 'VL2627-M-126'
        # The replacement is unique: the synthetic original IDs deliberately use 1/2.
        self.fixture.local[1]['id'] = 'reviewed-local-identity-B'
        self.assertEqual(self.result()['outcome'], 'PASS')


class FullSeasonTransportSafety(unittest.TestCase):
    def setUp(self):
        self.url = sources.fullseason_url('001', '023', '201', 'MALE')

    def response(self, body=b'{"result":{"status":200},"payload":{}}', *, status=200, url=None):
        response = MagicMock()
        response.__enter__.return_value = response
        response.status = status
        response.geturl.return_value = self.url if url is None else url
        response.read.return_value = body
        return response

    def test_anonymous_get_has_bounded_timeout_body_and_korean_headers(self):
        response = self.response()
        with patch.object(sources, 'build_opener') as build:
            opener = build.return_value
            opener.open.return_value = response
            result = sources.read_fullseason_json(self.url)
            build.assert_called_once_with(sources.NoRedirect)
            request = opener.open.call_args.args[0]
            headers = {key.lower(): value for key, value in request.header_items()}
            self.assertEqual(request.get_method(), 'GET')
            self.assertEqual(request.full_url, self.url)
            self.assertEqual(opener.open.call_args.kwargs, {'timeout': 20})
            self.assertEqual(headers['accept-language'], 'ko')
            self.assertEqual(headers['origin'], 'https://kovo.co.kr')
            self.assertEqual(headers['accept'], 'application/json')
            self.assertFalse({'authorization', 'cookie', 'x-api-key', 'proxy-authorization'} & set(headers))
            response.read.assert_called_once_with(sources.season_source.MAX_BYTES + 1)
            self.assertEqual(result, {'result': {'status': 200}, 'payload': {}})

    def test_unapproved_origin_query_credentials_and_redirects_never_follow(self):
        denied = [self.url.replace('user-api.kovo.co.kr', 'attacker.invalid'),
                  self.url.replace('https://', 'http://'),
                  self.url.replace('https://', 'https://name:password@'),
                  self.url.replace('user-api.kovo.co.kr', 'user-api.kovo.co.kr:443'),
                  self.url.replace('seasonCode=023', 'seasonCode=024'),
                  self.url + '&token=must-not-send', self.url + '&gender=2', self.url + '#fragment']
        for url in denied:
            with self.subTest(url_kind=denied.index(url)):
                with patch.object(sources, 'build_opener') as build:
                    with self.assertRaises(ValueError):
                        sources.read_fullseason_json(url)
                    build.assert_not_called()
        with self.assertRaises(ValueError):
            sources.NoRedirect().redirect_request(None, None, 302, 'Found', {}, 'https://attacker.invalid/')

    def test_status_or_returned_url_mismatch_blocks_before_reading_body(self):
        for response in [self.response(status=201), self.response(status=403),
                         self.response(url=self.url.replace('gender=1', 'gender=2'))]:
            with patch.object(sources, 'build_opener') as build:
                build.return_value.open.return_value = response
                with self.assertRaises(ValueError):
                    sources.read_fullseason_json(self.url)
                response.read.assert_not_called()

    def test_oversized_or_malformed_json_body_never_returns_a_snapshot(self):
        for body in [b'x' * (sources.season_source.MAX_BYTES + 1), b'{not-json', b'\xff\xfe\xff']:
            with patch.object(sources, 'build_opener') as build:
                response = self.response(body)
                build.return_value.open.return_value = response
                with self.assertRaises((ValueError, UnicodeError)):
                    sources.read_fullseason_json(self.url)
                response.read.assert_called_once_with(sources.season_source.MAX_BYTES + 1)


if __name__ == '__main__':
    unittest.main()
