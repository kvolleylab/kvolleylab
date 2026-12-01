"""Bounded read-only adapters; raw Drive rows never enter audit output."""
from datetime import datetime
from collections import Counter
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import sys
from urllib.parse import quote
from urllib.request import Request, urlopen, build_opener, HTTPRedirectHandler

from .core import assessed, check, finding, now_kst
from .checks import compare_matches

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kovo_match_schedule_bridge as bridge
import kovo_vleague_source as season_source

MAX_BYTES = 4_000_000
MASTER_COLUMNS = ['MatchID', 'SeasonID', '성별', '라운드', '단계', '날짜', '요일', '시간(KST)',
                  '홈팀', '원정팀', '경기장', '도시', '상태', '홈세트', '원정세트', '세트스코어',
                  'SourceURL', '검증상태', '비고']


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError('Redirect rejected')


def get_json(url, *, token=None):
    headers = {'Accept': 'application/json', 'User-Agent': 'KVL-Quality-Audit/1'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    req = Request(url, method='GET', headers=headers)
    with build_opener(NoRedirect).open(req, timeout=20) as response:
        body = response.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            raise ValueError('Size limit')
    return json.loads(body)


def official_row(raw, kind, mapping=None, local=()):
    """Reuse observed KOVO parser, add known 2026-27 season identity, never match by name alone."""
    # Unknown explicit state must not be silently treated as a completed match.
    explicit = raw.get('status')
    if explicit not in (None, 'SCHEDULED', 'LIVE', 'FINAL', 'CANCELLED', 'POSTPONED'):
        raise ValueError('Unknown official state')
    item = bridge.normalize(raw, kind)
    g = {'MALE': 'men', 'FEMALE': 'women'}[item['gender']]
    if item['season_id'] == '824' and item['match_type'] == '002':
        mid = f"KOVOCUP26-{item['number']:02d}"
        season = 'kovo-cup-2026'
        stage = bridge.ROUND_CODES.get(item['phase_id'])
    elif item['season_id'] == '023' and item['match_type'] == '001' and item['phase_id'] == '201':
        if mapping is None:
            mapping = json.loads(Path(__file__).with_name('provider-map.json').read_text())['matches']
        mid = mapping.get(item['source_key'])
        season = 'v-league-2026-27'
        if type(raw.get('round')) is not int or not 1 <= raw['round'] <= 6:
            raise ValueError('Unknown league round')
        stage = f"{raw['round']}라운드"
        if not mid:
            candidates = [m for m in local if m['season_id'] == season and m['gender'] == g
                          and m['date'] == item['date'] and m['stage'] == stage
                          and m['home_name'] == item['home']['name'] and m['away_name'] == item['away']['name']]
            if len(candidates) != 1:
                return None
            mid = candidates[0]['id']
    else:
        return None
    if not stage:
        raise ValueError('Unknown Cup stage')
    state = explicit.lower() if explicit else item['status']
    if explicit in ('CANCELLED', 'POSTPONED') and raw.get('endTime'):
        raise ValueError('Conflicting official cancellation')
    result = dict(id=mid, date=item['date'], gender=g, season_id=season,
                  stage=stage, home_name=item['home']['name'], away_name=item['away']['name'], status=state)
    time = str(raw.get('startTime') or '')[:5]
    # Ended endpoint startTime is ACTUAL first serve, not the scheduled fixture time.
    if state == 'scheduled' and re.fullmatch(r'\d{2}:\d{2}', time):
        result['time'] = time
    if state == 'final':
        result['score'] = item['sets_won']
    elif state in {'scheduled', 'postponed', 'cancelled'}:
        result['score'] = None
    return result


FULLSEASON_PHASES = {'212': ('조별리그', 9), '213': ('준결승', 2), '214': ('결승전', 1)}
FULLSEASON_SCOPE = {('kovo-cup-2026', 'men'): 12, ('kovo-cup-2026', 'women'): 12,
                    ('v-league-2026-27', 'men'): 126, ('v-league-2026-27', 'women'): 126}


def fullseason_url(match_type, season_code, phase_id, gender, page=0):
    """Only eight observed public schedule routes and bounded pagination."""
    season_source.require((match_type, season_code, phase_id) in
                          {('001', '023', '201'), *(('002', '824', p) for p in FULLSEASON_PHASES)}
                          and gender in season_source.GENDERS and type(page) is int and 0 <= page < 10,
                          'Unapproved full-season request')
    return (bridge.ORIGIN + '/stat/game-schedule?gcode=' + match_type + '&seasonCode=' + season_code
            + '&leagueCode=' + phase_id + '&gender=' + season_source.GENDERS[gender]
            + '&page=' + str(page) + '&size=200')


def read_fullseason_json(url):
    """Anonymous bounded GET. Never forwards auth, cookies or redirects."""
    allowed = {fullseason_url(kind, season, phase, gender, page)
               for kind, season, phases in [('001', '023', ['201']), ('002', '824', FULLSEASON_PHASES)]
               for phase in phases for gender in season_source.GENDERS for page in range(10)}
    season_source.require(url in allowed, 'Unapproved full-season request')
    request = Request(url, method='GET', headers={
        'Accept': 'application/json', 'Accept-Language': 'ko', 'Origin': 'https://kovo.co.kr',
        'Referer': 'https://kovo.co.kr/games/v-leagues/schedules', 'X-Service-Name': 'user',
        'User-Agent': 'KVL-Quality-Audit/2'})
    with build_opener(NoRedirect).open(request, timeout=20) as response:
        season_source.require(response.status == 200 and response.geturl() == url,
                              'Unexpected full-season response')
        body = response.read(season_source.MAX_BYTES + 1)
        season_source.require(len(body) <= season_source.MAX_BYTES, 'Full-season response too large')
    return json.loads(body)


def _cup_fullseason_row(raw, gender, phase, url, observed_at):
    """2026-11-30 public full-schedule contract, not the rolling response shape."""
    require, integer = season_source.require, season_source.integer
    require(isinstance(raw, dict) and raw.get('seasonCode') == '824'
            and raw.get('leagueCode') == raw.get('gpart') == phase
            and raw.get('gender') == season_source.GENDERS[gender], 'Cup source identity mismatch')
    require(raw.get('seasonName') == '2026 여수·NH농협컵 프로배구대회'
            and raw.get('leagueName') == FULLSEASON_PHASES[phase][0], 'Cup source label mismatch')
    number = integer(raw.get('gnum'), 'gnum', minimum=1, maximum=24)
    offset = 12 if gender == 'MALE' else 0
    expected_numbers = {'212': range(1 + offset, 10 + offset),
                        '213': range(10 + offset, 12 + offset), '214': [12 + offset]}[phase]
    require(number in expected_numbers and type(raw.get('round')) is int and raw['round'] == 1,
            'Cup source number or round mismatch')
    day = season_source.valid_date(raw.get('gdate'), 'gdate')
    require(day.year == 2026, 'Cup date outside season')
    start = season_source.clock_value(raw.get('gstime'), 'gstime')
    end = season_source.clock_value(raw.get('getime'), 'getime', empty=True)
    sides = {}
    for side, code_key, name_key in [('home', 'hcode', 'hsname'), ('away', 'acode', 'asname')]:
        code = raw.get(code_key)
        require(isinstance(code, str) and re.fullmatch(r'[12]\d{3}', code)
                and code[0] == season_source.GENDERS[gender], 'Cup team identity missing')
        sides[side] = {'provider_code': code, 'name': season_source.text_value(raw.get(name_key), name_key)}
    require(sides['home']['provider_code'] != sides['away']['provider_code'], 'Same Cup team on both sides')
    won = {'home': integer(raw.get('hspoint'), 'hspoint', maximum=3),
           'away': integer(raw.get('aspoint'), 'aspoint', maximum=3)}
    points, trailing = [], False
    for index in range(1, 6):
        h = integer(raw.get(f'hs{index}point'), 'home set points', maximum=199)
        a = integer(raw.get(f'as{index}point'), 'away set points', maximum=199)
        if h == a == 0:
            trailing = True
        else:
            require(not trailing, 'Gap in Cup set points')
            points.append({'home': h, 'away': a})
    if end is not None:
        season_source.validate_final_sets(points, won)
        state = 'final'
        require(raw.get('result') == ('W' if won['home'] > won['away'] else 'L'), 'Cup winner mismatch')
    elif points or max(won.values()):
        require(min(won.values()) < 3 and raw.get('result') in (None, '', 'W', 'L'), 'Cup live state invalid')
        state = 'live'
    else:
        require(raw.get('result') in (None, ''), 'Scheduled Cup winner marker')
        state = 'scheduled'
    return dict(source_key=f'824:002:{gender}:{number}', number=number, season_id='824',
                match_type='002', phase_id=phase, gender=gender, round=1, date=day.isoformat(),
                time=start, status=state, home=sides['home'], away=sides['away'], sets_won=won,
                sets=points or None, source_url=url, observed_at=observed_at)


def _cup_fullseason(fetch, gender, phase, observed_at):
    require, integer = season_source.require, season_source.integer
    expected, rows, urls, page_size, pages = FULLSEASON_PHASES[phase][1], [], [], None, None
    for number in range(10):
        url = fullseason_url('002', '824', phase, gender, number)
        payload = season_source.envelope_payload(fetch(url))
        require(isinstance(payload, dict) and isinstance(payload.get('content'), list)
                and isinstance(payload.get('page'), dict), 'Cup page contract missing')
        meta, content = payload['page'], payload['content']
        size = integer(meta.get('size'), 'page.size', minimum=1, maximum=200)
        total = integer(meta.get('totalElements'), 'page.totalElements', minimum=1, maximum=12)
        count = integer(meta.get('totalPages'), 'page.totalPages', minimum=1, maximum=10)
        require(type(meta.get('number')) is int and meta['number'] == number
                and total == expected and count == math.ceil(total / size)
                and (page_size is None or size == page_size) and (pages is None or pages == count)
                and len(content) == min(size, total - number * size), 'Cup pagination incomplete')
        page_size, pages = size, count
        rows.extend(_cup_fullseason_row(raw, gender, phase, url, observed_at) for raw in content)
        urls.append(url)
        if number + 1 == pages:
            break
    require(len(rows) == expected and len({r['source_key'] for r in rows}) == expected,
            'Cup phase coverage incomplete')
    return rows, dict(gender=gender, phase=phase, expected=expected, received=len(rows),
                      pages=pages, source_urls=urls)


def _live_fullseason_findings(local, source, scope, checked):
    """Compare known public live observations; absent points are not disagreement.

    A commit snapshot and a later poll are different observations. Preserve
    their times and exact discrepancies without inventing a freshness waiver.
    Incomplete completed-set prefixes still block the complete audit.
    """
    mid, errors = local['id'], []
    metadata = local.get('live_observation')
    metadata = metadata if isinstance(metadata, dict) else {}

    def timestamp(value):
        try:
            stamp = datetime.fromisoformat(value.replace('Z', '+00:00'))
            return stamp if stamp.tzinfo is not None else None
        except (AttributeError, TypeError, ValueError):
            return None

    local_at, remote_at = timestamp(metadata.get('observed_at')), timestamp(source['observed_at'])
    context = dict(match_id=mid, official_source_key=source['source_key'],
                   local_observed_at=local_at.isoformat() if local_at else None,
                   source_observed_at=remote_at.isoformat() if remote_at else None,
                   observation_times=('DIFFERENT' if local_at and remote_at and local_at != remote_at
                                      else 'SAME' if local_at and remote_at else 'NOT VERIFIED'))

    def add(rule, actual, expected, *, verified=True):
        errors.append(finding(rule, scope, mid + ':score', severity='P1',
            status='CONFIRMED' if verified else 'NOT VERIFIED', actual=actual, expected=expected,
            related=context, source_url=source['source_url'], source_checked_at=checked))

    won = source['sets_won']
    source_points = source['sets'] or []
    source_prefix = season_source.verified_live_sets(source_points, won)
    count = sum(won.values())
    if len(source_prefix) != count:
        add('SOURCE_LIVE_SET_POINTS_INCOMPLETE', dict(set_wins=won, verified_completed_sets=len(source_prefix)),
            dict(required_completed_sets=count), verified=False)
    next_set_reached_end = False
    if len(source_points) == count + 1 and count < 5:
        current = source_points[count]
        target = 15 if count == 4 else 25
        # A legitimate ongoing rally has not yet reached a two-point winning
        # margin at the set target. Both a legal terminal score with lagging
        # counters and impossible overshoot (e.g. 26:15) remain unverified.
        next_set_reached_end = (max(current.values()) >= target
                                and abs(current['home'] - current['away']) >= 2)
    if max(won.values()) == 3 or len(source_points) > count + 1 or next_set_reached_end:
        add('SOURCE_LIVE_COUNTER_OR_FINALITY_UNVERIFIED', 'points/counters or end marker not yet corroborated',
            'coherent in-progress counters and completed-set prefix', verified=False)
    if local.get('status') != 'live':
        # The shared comparator records the actual status disagreement. A
        # scheduled/final row is not required to carry provisional live fields.
        return errors
    provenance_valid = (metadata.get('source_key') == source['source_key']
        and metadata.get('source_url') == source['source_url'] and local_at and remote_at
        and local_at <= remote_at and local_at.astimezone(season_source.KST).date().isoformat() == source['date'])
    if not provenance_valid:
        add('LOCAL_LIVE_PROVENANCE_UNVERIFIED', 'missing, mismatched or invalid observation provenance',
            'same official identity/source and valid same-day observation time', verified=False)
    if metadata.get('final_score_present'):
        add('LOCAL_LIVE_FINAL_SCORE_CONFLICT', 'confirmed score on live record', 'provisional liveScore only')

    score = local.get('score')
    valid_score = (isinstance(score, dict) and all(type(score.get(k)) is int and 0 <= score[k] <= 3
                   for k in ('home', 'away')) and min(score[k] for k in ('home', 'away')) < 3)
    if not valid_score:
        add('LOCAL_LIVE_SCORE_INVALID', 'missing or invalid live set-win counters', 'integer liveScore counters')
        return errors
    local_won = {k: score[k] for k in ('home', 'away')}
    if local_won != won:
        add('SOURCE_LIVE_WINS', local_won, won)
    if max(local_won.values()) == 3:
        add('LOCAL_LIVE_FINALITY_UNVERIFIED', 'third win without confirmed final score',
            'officially confirmed complete result', verified=False)
    points = score.get('sets')
    valid_points = (isinstance(points, list) and len(points) <= 5 and all(isinstance(p, dict)
        and all(type(p.get(k)) is int and 0 <= p[k] <= 199 for k in ('home', 'away')) for p in points))
    if not valid_points:
        add('LOCAL_LIVE_SET_POINTS_INVALID', 'missing or invalid liveSets', 'bounded completed-set list')
        return errors
    local_prefix = season_source.verified_live_sets(points, local_won)
    if len(local_prefix) != len(points):
        add('LOCAL_LIVE_SET_POINTS_INVALID', 'nonterminal or counter-conflicting liveSets',
            'only legal completed sets corroborated by local liveScore')
    if len(local_prefix) != sum(local_won.values()):
        add('LOCAL_LIVE_SET_POINTS_INCOMPLETE', dict(set_wins=local_won, verified_completed_sets=len(local_prefix)),
            dict(required_completed_sets=sum(local_won.values())), verified=False)
    set_metadata = metadata.get('sets')
    if not (isinstance(set_metadata, list) and len(set_metadata) == len(points)
            and all(isinstance(p, dict) and p.get('status') == 'completed'
                and timestamp(p.get('observed_at')) and local_at
                and timestamp(p['observed_at']) <= local_at
                and timestamp(p['observed_at']).astimezone(season_source.KST).date().isoformat() == source['date']
                for p in set_metadata)):
        add('LOCAL_LIVE_SET_PROVENANCE_UNVERIFIED', 'missing or invalid completed-set observation metadata',
            'same-day completed observations no later than liveScore', verified=False)
    for index, (left, right) in enumerate(zip(local_prefix, source_prefix), 1):
        if left != right:
            add('SOURCE_LIVE_SET_POINTS_' + str(index),
                dict(set=index, home=left['home'], away=left['away']),
                dict(set=index, home=right['home'], away=right['away']))
    return errors


def fullseason_check(local, fetch=read_fullseason_json):
    """Complete 24 Cup + 252 regular fixtures; fail closed on source uncertainty."""
    scope, checked = 'official:full-season', now_kst()
    coverage, observed, failure_stage = [], [], 'LOCAL_SCOPE'
    try:
        require = season_source.require
        require(Counter((r.get('season_id'), r.get('gender')) for r in local) == Counter(FULLSEASON_SCOPE)
                and len({r['id'] for r in local}) == 276, 'Local full-season scope incomplete')
        mapping = {}
        failure_stage = 'LOCAL_IDENTITY'
        for row in local:
            if row['season_id'] != 'v-league-2026-27':
                continue
            key = row.get('official_source_key')
            gender = 'MALE' if row['gender'] == 'men' else 'FEMALE'
            require(isinstance(key, str) and re.fullmatch('023:001:' + gender + r':[1-9]\d{0,2}', key)
                    and key not in mapping, 'Local official identity missing or duplicate')
            mapping[key] = row['id']

        def strict_fetch(url):
            payload = fetch(url)
            # A newly introduced cancellation/state field needs an observed
            # contract; do not let the legacy score-derived parser ignore it.
            body = season_source.envelope_payload(payload)
            require(isinstance(body, dict) and isinstance(body.get('content'), list), 'Source content missing')
            for row in body['content']:
                require(isinstance(row, dict) and row.get('status') is None, 'Unreviewed explicit source state')
            return payload

        for gender in ('MALE', 'FEMALE'):
            failure_stage = 'LEAGUE_' + gender
            rows, evidence = season_source.read_gender_schedule(
                strict_fetch, season='2026-27', gender=gender, observed_at=checked,
                allow_final_supplement=False)
            coverage.append(dict(evidence, season_id='v-league-2026-27', phase='201'))
            observed.extend(rows)
            cup = []
            for phase in FULLSEASON_PHASES:
                failure_stage = 'CUP_' + gender + '_' + phase
                rows, evidence = _cup_fullseason(strict_fetch, gender, phase, checked)
                coverage.append(dict(evidence, season_id='kovo-cup-2026'))
                cup.extend(rows)
            require(len(cup) == 12 and len({r['source_key'] for r in cup}) == 12
                    and len({r[s]['provider_code'] for r in cup for s in ('home', 'away')}) == 7,
                    'Cup gender coverage incomplete')
            observed.extend(cup)
        require(len(observed) == 276 and len({r['source_key'] for r in observed}) == 276,
                'Full-season source identity duplicate')
        failure_stage = 'REMOTE_IDENTITY_MAPPING'
        remote, live_findings, live_covered = [], [], []
        local_by_id = {row['id']: row for row in local}
        for row in observed:
            cup = row['match_type'] == '002'
            mid = f"KOVOCUP26-{row['number']:02d}" if cup else mapping.get(row['source_key'])
            require(mid is not None, 'Official source identity is not mapped')
            converted = dict(id=mid, date=row['date'], gender='men' if row['gender'] == 'MALE' else 'women',
                             season_id='kovo-cup-2026' if cup else 'v-league-2026-27',
                             stage=bridge.ROUND_CODES[row['phase_id']] if cup else f"{row['round']}라운드",
                             home_name=row['home']['name'], away_name=row['away']['name'],
                             status=row['status'], source_url=row['source_url'], score=None)
            if row['status'] == 'scheduled':
                converted['time'] = row['time']
            elif row['status'] == 'live':
                # Live stores only corroborated completed points, never the
                # current rally. Compare its own observation contract below.
                converted.pop('score')
                converted['live_observation'] = dict(score=dict(row['sets_won'], sets=row['sets'] or []),
                    observed_at=row['observed_at'], source_key=row['source_key'])
                live_covered.append(mid + ':score')
                live_findings.extend(_live_fullseason_findings(local_by_id[mid], row, scope, checked))
            else:
                # Existing audit contract: recorded first serve may replace
                # planned fixture time. Never turn it into a schedule edit.
                converted['score'] = dict(row['sets_won'], sets=row['sets'] or [])
            remote.append(converted)
        require(len({r['id'] for r in remote}) == 276, 'Mapped official identity duplicate')
        result = compare_matches(local, remote, scope, checked_at=checked, complete=True)
        if live_covered:
            result = assessed(scope, result['findings'] + live_findings, count=result['count'],
                              covered=result['covered_entities'] + live_covered, note=result['note'])
            if any(f['verification'] == 'NOT VERIFIED' for f in live_findings):
                result['complete'] = False
        result.update(source_checked_at=checked, source_coverage=coverage,
                      source_digest=sha256(json.dumps(remote, ensure_ascii=False, sort_keys=True,
                                                      separators=(',', ':')).encode()).hexdigest(),
                      final_time_semantics='actual_start_not_planned_fixture_time',
                      compared_fields=['identity', 'date', 'gender', 'season', 'teams', 'stage', 'status',
                                       'scheduled_time', 'set_wins', 'all_set_points'])
        result['note'] = ('공식 전체 276경기: 컵 남녀 각12(조별9·준결2·결승1), 정규리그 남녀 각126. '
                          '공식 ID·일자·팀·단계·상태·세트승수·종료 전체/진행 완료 세트점수 전수 비교. '
                          '진행 관측시각 차이는 면제하지 않으며 완료 세트 증거 부족은 미검증으로 차단. '
                          '예정경기 시각 비교; 종료/진행 기록시각은 실제 시작으로 예정시각 비교에 사용하지 않음.')
        result['evidence'] = {key: result[key] for key in ('source_coverage', 'source_digest',
                              'final_time_semantics', 'compared_fields')}
        return result
    except Exception as exc:
        result = check(scope, 'NOT VERIFIED', complete=False, operational=True,
                       note='공식 전수 접근/완전성/신원/세트 계약 검증 실패: ' + failure_stage + ' / ' + type(exc).__name__)
        result.update(source_checked_at=checked, source_coverage=coverage,
                      evidence={'source_coverage': coverage, 'source_failure_stage': failure_stage})
        return result


def official_checks(local, fetch=bridge.read_public_json, fullseason_fetch=read_fullseason_json):
    results, combined, conflicted, unmapped, evidence_urls = [], {}, set(), 0, {}
    for kind, path in [('main', bridge.SOURCE_PATHS[2]), ('female', bridge.SOURCE_PATHS[0]),
                       ('ended', bridge.SOURCE_PATHS[1])]:
        key = 'official:' + kind
        try:
            raw = fetch(path)
            rows = [official_row(r, kind, local=local) for r in raw]
            unmapped += sum(r is None for r in rows)
            rows = [r for r in rows if r]
            for row in rows:
                if row['id'] in combined and combined[row['id']] != row:
                    conflicted.add(row['id'])
                combined[row['id']] = row
                evidence_urls[row['id']] = bridge.ORIGIN + path
            c = check(key, 'PASS', count=len(rows), note='기존 수집기 읽기 성공; 경기 비교는 통합 관측 검사')
            c.update(source_url=bridge.ORIGIN + path, source_checked_at=now_kst())
            results.append(c)
        except Exception as exc:
            # No exception message, URL query, response or credentials in public logs.
            results.append(check(key, 'NOT VERIFIED', note='공식 출처 접근/계약 검증 실패: ' + type(exc).__name__, complete=False, operational=True))
    results.append(compare_matches(local, [dict(r, source_url=evidence_urls[k]) for k, r in combined.items() if k not in conflicted],
        'official:observed', source_url='https://kovo.co.kr/games/v-leagues/schedules',
        checked_at=now_kst(), complete=False))
    if conflicted or unmapped:
        results.append(check('official:identity-coverage', 'NOT VERIFIED', count=len(conflicted) + unmapped,
                             note='미연결 또는 관측 간 상충 경기; 임의 매칭/결과 확정 금지'))
    results.append(fullseason_check(local, fetch=fullseason_fetch))
    return results


def master_rows(values):
    if not values or values[0][:19] != MASTER_COLUMNS:
        raise ValueError('Unsupported MASTER header')
    records = []
    for row in values[1:]:
        if not row or not any(row):
            continue
        row = list(row) + [None] * (19 - len(row))
        mid, season, gender, rnd, phase, date, _, time, home, away, _, _, state, hs, aws, sets = row[:16]
        if not mid or gender not in ('남자', '여자') or season not in ('kovo-cup-2026', 'v-league-2026-27'):
            raise ValueError('Unsupported MASTER row')
        status = {'예정': 'scheduled', '종료': 'final', '연기': 'postponed', '취소': 'cancelled', '진행중': 'live'}.get(state)
        if status is None:
            raise ValueError('Unknown MASTER status')
        score = None
        if hs not in (None, '') or aws not in (None, ''):
            parsed = []
            points = str(sets or '').strip()
            # Both existing MASTERs use the same scores; the league separates
            # sets with commas while the cup uses spaces. Reject empty tokens,
            # prose, incomplete scores and punctuation outside these formats.
            if points and not re.fullmatch(r'\d+-\d+(?:(?:\s*,\s*|\s+)\d+-\d+)*', points):
                raise ValueError('Unknown set-point format')
            for s in re.split(r'\s*,\s*|\s+', points) if points else []:
                h, a = map(int, s.split('-')); parsed.append({'home': h, 'away': a})
            score = dict(home=int(hs), away=int(aws), sets=parsed)
        records.append(dict(id=mid, season_id=season, gender='men' if gender == '남자' else 'women',
                            stage=str(rnd) + '라운드' if phase == '정규리그' else phase,
                            date=date, time=time, home_name=home, away_name=away, status=status, score=score))
    return records


def _drive_input(name, mapping, *, fetch=None):
    """GET a fixed public-facts range using an existing short-lived token or ADC.

    The trusted caller must mint Sheets-readonly credentials. This adapter does
    not request credentials, change permissions, or authorize a PR to use them.
    Neither a worksheet override nor a caller-provided URL is accepted.
    """
    if (not isinstance(mapping, dict) or not set(mapping) <= {'cup', 'league'}
            or any(not isinstance(entry, dict) or set(entry) != {'id'}
                   or not isinstance(entry['id'], str)
                   or not re.fullmatch(r'[a-zA-Z0-9_-]{10,200}', entry['id'])
                   for entry in mapping.values())
            or len({entry['id'] for entry in mapping.values()}) != len(mapping)):
        raise ValueError('Invalid Drive target mapping')
    if name not in mapping:
        return None
    token = os.environ.get('KVL_GOOGLE_ACCESS_TOKEN')
    if token is not None:
        if not token or len(token) > 8192 or any(not 33 <= ord(c) <= 126 for c in token):
            raise ValueError('Invalid access token')
    elif os.environ.get('GOOGLE_APPLICATION_CREDENTIALS'):
        import google.auth
        from google.auth.transport.requests import Request as AuthRequest
        credentials, _ = google.auth.default(scopes=['https://www.googleapis.com/auth/spreadsheets.readonly'])
        credentials.refresh(AuthRequest())
        token = credentials.token
    else:
        return None
    # Existing workload-identity Actions can provide a token without writing a
    # credential file or adding google-auth to every PR shard's dependencies.
    fetch = fetch or get_json
    file_id = mapping[name]['id']
    base = 'https://sheets.googleapis.com/v4/spreadsheets/' + file_id
    fields = quote('spreadsheetId,sheets(properties(title))', safe='')
    metadata = fetch(base + '?fields=' + fields, token=token)
    if (not isinstance(metadata, dict) or metadata.get('spreadsheetId') != file_id
            or not isinstance(metadata.get('sheets'), list)
            or sum(isinstance(s, dict) and isinstance(s.get('properties'), dict)
                   and s['properties'].get('title') == '경기일정_MASTER'
                   for s in metadata['sheets']) != 1):
        raise ValueError('Drive target metadata mismatch')
    rng = quote("'경기일정_MASTER'!A1:S600", safe='')
    payload = fetch(base + '/values/' + rng, token=token)
    if (not isinstance(payload, dict) or payload.get('majorDimension') != 'ROWS'
            or payload.get('range') not in ("'경기일정_MASTER'!A1:S600", '경기일정_MASTER!A1:S600')
            or not isinstance(payload.get('values'), list)
            or len(payload['values']) > 600
            or any(not isinstance(row, list) or len(row) > 19 for row in payload['values'])):
        raise ValueError('Drive range mismatch')
    return payload


def drive_checks(local, input_dir=None):
    """Opt-in private local export or allowlisted Sheets read with read-only credentials."""
    results = []
    # File IDs are never hardcoded/published here; configure a private mapping in a Secret.
    for name, season in [('cup', 'kovo-cup-2026'), ('league', 'v-league-2026-27')]:
        scope = 'drive:' + name
        try:
            mapping = json.loads(os.environ.get('KVL_AUDIT_DRIVE_MAP', '{}'))
            if input_dir:
                payload = json.loads((Path(input_dir) / f'{name}-master.json').read_text())
            else:
                payload = _drive_input(name, mapping)
            if payload is None:
                results.append(check(scope, 'NOT VERIFIED', note='Actions 읽기 전용 Drive 인증 미설정; 자료 미접근이며 데이터 누락 아님', operational=True))
                continue
            remote = master_rows(payload['values'])
            selected = [m for m in local if m['season_id'] == season]
            results.append(compare_matches(selected, remote, scope, checked_at=now_kst(), complete=True, sensitive=True))
        except Exception as exc:
            results.append(check(scope, 'NOT VERIFIED', note='MASTER 접근/스키마 검증 실패: ' + type(exc).__name__, complete=False, operational=True))
    return results


def deployed_checks(root, slugs, fetch=get_json):
    results = []
    for slug in slugs:
        scope = 'deployed:' + slug
        path = f'data/competitions/{slug}/data.json'
        url = 'https://kvolleylab.com/' + path
        try:
            actual = fetch(url)
            expected = json.loads((Path(root) / path).read_text())
            from .core import finding, assessed
            # Structural equality ignores transport whitespace, never derives deployment time from Last-Modified.
            errors = [] if actual == expected else [finding('DEPLOYED_DATA_DIFF', scope, slug,
                path=path, severity='P2', status='SUSPECTED', actual='different content', expected='current commit',
                source_url=url, source_checked_at=now_kst())]
            results.append(assessed(scope, errors, count=len(expected.get('matches', [])), covered=[slug],
                                    note='운영 JSON과 검사 commit 구조 비교; 배포 시각의 증명과 구분'))
        except Exception as exc:
            results.append(check(scope, 'NOT VERIFIED', note='홈페이지 데이터 접근 실패: ' + type(exc).__name__, complete=False, operational=True))
    return results
