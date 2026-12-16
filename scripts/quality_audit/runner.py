"""Orchestrate independent checks with explicit coverage; keep evidence outside the site."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from . import checks as rules
from .core import check, assessed, finding, now_kst, reconcile, public_finding, render_markdown
from .sources import official_checks, drive_checks, deployed_checks

CORE_TESTS = [
    'home-gender-matches.test.cjs',
    'today-match-summary.test.cjs',
    'competition-v2-config.test.cjs', 'competition-v2-data-contract.test.cjs',
    'competition-v2-production-starter.test.cjs', 'competition-calendar-gender.test.cjs',
    'kovo-cup-production-template-20261027.test.cjs', 'competition-v2-pro-cup-pool-columns.test.cjs',
    'kovo-cup-desktop-matchup-alignment.test.cjs', 'kovo-cup-rosters.test.cjs',
    'vleague-rosters.test.cjs', 'vleague-match-summary.test.cjs', 'vleague-postseason.test.cjs',
    'domestic-home-v2.test.cjs', 'draft-applicants.test.mjs', 'draft-lottery.test.mjs',
    'draft-profile-routing.test.mjs', 'player-reviewed-identities.test.mjs',
    'player-integration.test.mjs', 'player-profile-coverage.test.mjs',
    # PR #199 is now on main. Reuse its existing invariants and DOM checks.
    'draft-board.test.mjs', 'draft-board-store.test.mjs', 'draft-board-ui.test.mjs',
    'draft-board-observed.test.mjs', 'draft-applicant-list.test.mjs', 'draft-women.test.mjs',
    'inha-domestic-profiles.test.cjs',
]


def execute(command, root, timeout=90):
    return subprocess.run(command, cwd=root, env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'},
                          text=True, capture_output=True, timeout=timeout)


def implementation_digest(root):
    files = list((root / 'scripts/quality_audit').glob('*.py'))
    files += list((root / 'scripts/quality_audit').glob('*.cjs'))
    files += list((root / 'scripts/quality_audit').glob('*.json'))
    files += [root / 'scripts/quality_audit/requirements.txt', root / 'tests/test_quality_audit.py',
              root / '.github/workflows/kvl-quality-audit-v1.yml']
    digest = hashlib.sha256()
    for file in sorted(files):
        digest.update(file.relative_to(root).as_posix().encode() + b'\0' + file.read_bytes() + b'\0')
    return digest.hexdigest()


def inventory(root):
    import yaml
    rows, findings, covered = [], [], []
    for p in sorted((root / '.github/workflows').glob('*.y*ml')):
        rel, scope = p.relative_to(root).as_posix(), 'workflow-safety'
        covered.append(rel)
        source_digest = None
        try:
            raw = p.read_bytes()
            source_digest = hashlib.sha256(raw).hexdigest()
            data = yaml.safe_load(raw.decode('utf-8'))
            if not isinstance(data, dict):
                raise ValueError('WORKFLOW_SCHEMA')
            triggers = data.get('on', data.get(True))
            # GitHub accepts a single event, a list, or an event configuration.
            if isinstance(triggers, str):
                triggers = {triggers: None}
            elif isinstance(triggers, list):
                if (not all(isinstance(event, str) and event for event in triggers)
                        or len(triggers) != len(set(triggers))):
                    raise ValueError('WORKFLOW_SCHEMA')
                triggers = dict.fromkeys(triggers)
            if (not isinstance(triggers, dict) or not triggers
                    or not all(isinstance(event, str) and event for event in triggers)
                    or not isinstance(data.get('jobs'), dict) or not data['jobs']):
                raise ValueError('WORKFLOW_SCHEMA')
            perms = data.get('permissions', {})
            job_permissions, run_steps = [], []
            def valid_permissions(value):
                return (value in ('read-all', 'write-all') if isinstance(value, str)
                        else isinstance(value, dict) and all(isinstance(key, str)
                            and permission in ('read', 'write', 'none') for key, permission in value.items()))
            if not valid_permissions(perms):
                raise ValueError('WORKFLOW_SCHEMA')
            for job_id, job in data.get('jobs', {}).items():
                if not isinstance(job_id, str) or not isinstance(job, dict):
                    raise ValueError('WORKFLOW_SCHEMA')
                effective = job.get('permissions', data.get('permissions', 'repository-default'))
                if effective != 'repository-default' and not valid_permissions(effective):
                    raise ValueError('WORKFLOW_SCHEMA')
                job_permissions.append(dict(job=job_id, permissions=effective,
                                            condition=job.get('if', 'always eligible by event')))
                steps = job.get('steps', [])
                if (not isinstance(steps, list) or not all(isinstance(step, dict) for step in steps)
                        or any(not isinstance(step['run'], str) for step in steps if 'run' in step)):
                    raise ValueError('WORKFLOW_SCHEMA')
                run_steps += [dict(job=job_id, index=index, run=step['run'])
                              for index, step in enumerate(steps) if 'run' in step]
            row = dict(path=rel, name=data.get('name', p.name), events=list(triggers),
                       schedule=triggers.get('schedule', []), permissions=perms,
                       job_permissions=job_permissions,
                       source_sha256=source_digest, run_step_count=len(run_steps),
                       run_steps_sha256=hashlib.sha256(json.dumps(run_steps,
                           ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest(),
                       commands=[s['run'].splitlines()[0][:150] if s['run'].splitlines() else '' for s in run_steps])
            rows.append(row)
            def writes(permission):
                return permission == 'write-all' or isinstance(permission, dict) and 'write' in permission.values()
            privileged = [row['job'] for row in job_permissions if writes(row['permissions'])]
            inherited = [row['job'] for row in job_permissions if row['permissions'] == 'repository-default']
            if writes(perms) or privileged:
                # A writer may be intentional. Do not label it a confirmed security breach.
                findings.append(finding('WORKFLOW_WRITE_REVIEW', scope, rel, path=rel,
                                        severity='P3', status='SUSPECTED', actual='workflow/job write permissions',
                                        expected='review necessity and branch restrictions'))
            if inherited:
                findings.append(finding('WORKFLOW_DEFAULT_PERMISSIONS_REVIEW', scope, rel, path=rel,
                                        severity='P3', status='SUSPECTED', actual='repository-default permissions',
                                        expected='independently verify inherited permissions'))
        except yaml.YAMLError as exc:
            line = getattr(getattr(exc, 'problem_mark', None), 'line', -1) + 1
            rows.append(dict(path=rel, source_sha256=source_digest, syntax='FAIL', line=line))
            findings.append(finding('WORKFLOW_YAML', scope, rel, path=rel, severity='P2',
                                    actual=f'YAML parse failure at line {line}', expected='valid YAML'))
        except (OSError, UnicodeError, ValueError, TypeError):
            # One unreadable/malformed workflow must not erase the other files'
            # inventory or prevent the independent path check from running.
            rows.append(dict(path=rel, source_sha256=source_digest, syntax='FAIL'))
            findings.append(finding('WORKFLOW_SCHEMA', scope, rel, path=rel, severity='P2',
                                    actual='unreadable file or invalid inventory structure',
                                    expected='readable workflow with events, jobs and valid permission/step types'))
    return rows, assessed('workflow-safety', findings, count=len(rows), covered=covered,
                           note='기존 권한/스케줄은 변경하지 않음. 쓰기 권한은 용도 검수 후보')


def regression(root):
    results = []
    # Some existing tests emit validation JSON. Run those unchanged in a disposable copy.
    with tempfile.TemporaryDirectory(prefix='kvl-audit-tests-') as temp:
        checkout = Path(temp) / 'repo'
        shutil.copytree(root, checkout, ignore=shutil.ignore_patterns('__pycache__', 'node_modules', '.audit', 'test-results'))
        # A git worktree pointer can be read by tests needing historical baseline blobs.
        for test in CORE_TESTS:
            scope = 'regression:' + test
            try:
                # The existing full catalog/profile sweep is CPU-heavy on hosted runners.
                timeout = 240 if test == 'player-profile-coverage.test.mjs' else 90
                run = execute(['node', '--experimental-vm-modules', '--test', '--test-reporter=tap', 'tests/' + test], checkout, timeout=timeout)
                if 'MODULE_NOT_FOUND' in run.stdout + run.stderr or 'fatal: path' in run.stdout + run.stderr:
                    results.append(check(scope, 'NOT VERIFIED', note='의존성 또는 과거 기준 commit 미접근; 회귀 실패와 구분', operational=True))
                    continue
                n = re.search(r'^# tests (\d+)', run.stdout, re.M)
                f = [] if run.returncode == 0 else [finding('REGRESSION_FAILED', scope, test,
                    path='tests/' + test, severity='P2', actual=run.returncode, expected=0)]
                c = assessed(scope, f, count=int(n[1]) if n else 1, covered=[test],
                             note='기존 테스트 그대로 호출; 임시 복사본만 쓰기 허용')
                c['evidence'] = {'exit_code': run.returncode,
                                 'stdout_sha256': hashlib.sha256(run.stdout.encode()).hexdigest()}
                results.append(c)
            except (OSError, subprocess.TimeoutExpired) as exc:
                results.append(check(scope, 'NOT VERIFIED', note='실행 환경 실패: ' + type(exc).__name__, operational=True))
        try:
            run = execute([sys.executable, '-B', '-m', 'unittest', 'discover', '-s', 'tests', '-p', 'test_*.py'], checkout)
            n = re.search(r'Ran (\d+) tests', run.stderr)
            f = [] if run.returncode == 0 else [finding('REGRESSION_FAILED', 'regression:python', 'python', severity='P2')]
            c = assessed('regression:python', f, count=int(n[1]) if n else 0, covered=['python'],
                         note='기존 수집기 및 신규 audit 합성 테스트')
            c['evidence'] = {'exit_code': run.returncode,
                             'stdout_sha256': hashlib.sha256((run.stdout + run.stderr).encode()).hexdigest()}
            results.append(c)
        except (OSError, subprocess.TimeoutExpired) as exc:
            results.append(check('regression:python', 'NOT VERIFIED', note=type(exc).__name__))
    return results


def notices(root):
    """Verify each reviewed event against its current, source-linked public row.

    A supplemental notice ID alone never proves application. This verifies only
    the stated event fields; it does not promote a review-hold player record or
    turn a historical notice snapshot into a live registration register.
    """
    from datetime import date
    base = 'data/kovo/official-notices/2026-27/'
    positions = {'세터': 'S', '아웃사이드히터': 'OH', '아포짓': 'OP',
                 '미들블로커': 'MB', '리베로': 'L'}
    compact = lambda value: re.sub(r'\s+', '', value) if isinstance(value, str) else ''
    covered, findings, applied, events = [], [], 0, []
    try:
        queue = rules.read(root, base + 'roster_review_queue.json')
        reviewed = rules.read(root, 'data/sources/v-league-2026-27/roster-audit.json')
        index = rules.read(root, base + 'index.json')
        events, reviews, originals = queue['blocked_events'], reviewed['supplementalChanges'], index['notices']
        if not all(isinstance(rows, list) and all(isinstance(row, dict) for row in rows)
                   for rows in (events, reviews, originals)):
            raise ValueError('Invalid notice collections')
        ids = [event.get('event_id') for event in events]
        if (any(not isinstance(eid, str) or not eid for eid in ids)
                or len(ids) != len(set(ids))):
            raise ValueError('Missing or duplicate event IDs')
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        error = finding('NOTICE_INPUT_CONTRACT', 'notices', 'review-evidence', status='NOT VERIFIED',
                        path=base, actual='missing, malformed or duplicate review evidence',
                        expected='complete unambiguous queue, original index and reviewed provenance')
        return check('notices', 'NOT VERIFIED', findings=[error], count=len(events) if isinstance(events, list) else 0,
                     complete=False, note='공시 입력·근거 미검증; 누락을 해결로 처리하지 않음')

    def applied_event(event):
        try:
            nid = str(event['notice_id'])
            url = 'https://kovo.co.kr/news/official-notices/' + nid
            if not nid.isdigit() or event.get('source_url') != url:
                return False
            matching = [r for r in reviews if str(r.get('noticeId')) == nid]
            source = [r for r in originals if str(r.get('id')) == nid]
            if len(matching) != 1 or len(source) != 1:
                return False
            review, original = matching[0], source[0]
            if (review.get('sourceUrl') != url or original.get('source_url') != url
                    or not review.get('team') or review['team'] != original.get('team')
                    or not compact(review.get('playerName'))
                    or compact(review['playerName']) != compact(event.get('name'))
                    or not review.get('title') or review['title'] != original.get('title')
                    or not review.get('publishedAt') or review['publishedAt'] != original.get('published_at')
                    or not re.fullmatch(r'[0-9a-f]{64}', review.get('textSha256', ''))
                    or not re.fullmatch(r'[0-9a-f]{64}', original.get('html_sha256', ''))):
                return False
            effective = review.get('effectiveDate')
            if not isinstance(effective, str) or date.fromisoformat(effective).isoformat() != effective:
                return False
            action = review.get('action')
            allowed_kind = {'military-return-registration': 'other_player_notice',
                            'position-change': 'position_change'}.get(action)
            if allowed_kind is None or event.get('kind') != allowed_kind or original.get('kind') != allowed_kind:
                return False  # An absent row does not prove a free-agent/transfer event.
            if action == 'military-return-registration' and (
                    '병역' not in original['title'] or '만료' not in original['title']
                    or '자유신분' in original['title']):
                return False
            source_events = original['events']
            if not isinstance(source_events, list) or not all(isinstance(row, dict) for row in source_events):
                return False
            exact = [row for row in source_events if row.get('event_id') == event['event_id']]
            if len(exact) != 1:
                return False
            source_event = exact[0]
            if (str(source_event.get('notice_id')) != nid or source_event.get('source_url') != url
                    or source_event.get('kind') != allowed_kind
                    or compact(source_event.get('player_name')) != compact(event.get('name'))
                    or source_event.get('gender') != original.get('gender')
                    or source_event.get('season') != '2026-27'
                    or source_event.get('effective_date') != effective):
                return False
            expected_position = review.get('position')
            parsed_position = source_event.get('new_position') if action == 'position-change' else source_event.get('position')
            if (expected_position not in positions.values()
                    or positions.get(parsed_position, parsed_position) != expected_position):
                return False
            if action == 'military-return-registration' and (
                    type(review.get('number')) is not int or review['number'] <= 0
                    or str(source_event.get('jersey_number')) != str(review['number'])):
                return False
            gender = {'남': 'men', '여': 'women'}.get(original.get('gender'))
            if gender is None:
                return False
            folder = 'data/competitions/v-league-' + gender + '-2026-27/'
            data, rosters = rules.read(root, folder + 'data.json'), rules.read(root, folder + 'rosters.json')
            teams = data['participants']
            if not isinstance(teams, list) or not all(isinstance(team, dict) for team in teams):
                return False
            codes, names = [team.get('code') for team in teams], [team.get('name') for team in teams]
            if (any(not isinstance(value, str) or not value for value in codes + names)
                    or len(set(codes)) != len(codes) or len(set(names)) != len(names)):
                return False
            team_codes = [team['code'] for team in teams if team.get('name') == review['team']]
            if len(team_codes) != 1:
                return False
            team = rosters[team_codes[0]]
            rows = team['players']
            if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
                return False
            matches = [row for row in rows if compact(row.get('name')) == compact(review['playerName'])]
            if len(matches) != 1:
                return False
            row = matches[0]
            if (not reviewed.get('sourceId') or row.get('sourceId') != reviewed['sourceId']
                    or team.get('sourceId') != reviewed['sourceId']
                    or not isinstance(row.get('playerId'), str) or not row['playerId']
                    or row.get('lastChangeSource') != url
                    or not re.fullmatch(r'https://kovo\.co\.kr/news/official-notices/[0-9]+', row.get('registrationSource', ''))
                    or row.get('registrationDate') != effective
                    or row.get('position') != expected_position):
                return False
            if action == 'military-return-registration' and row.get('registrationSource') != url:
                return False
            if 'number' in review and (type(row.get('number')) is not int or row['number'] != review['number']):
                return False
            return True
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return False

    # Owner-approved 2026-12-15 historical evidence only. The underlying
    # collector queue and registration decisions remain untouched.
    from .notice_evidence_v2 import PINS, REPORT, snapshot
    historical = {}
    required = {str(n) + '-01' for n in PINS}
    if (Path(root) / REPORT).is_file() or required.intersection(ids) or any(
            str(n.get('id')) + '-01' in required for n in originals):
        missing = (required | {'158242-01'}).difference(ids)
        for eid in sorted(missing):
            findings.append(finding('NOTICE_MISSING_REVIEW_EVENT', 'notices', eid,
                                    status='NOT VERIFIED', path=base + 'roster_review_queue.json',
                                    actual='missing snapshot event', expected='preserved event or new review'))
        try:
            historical = snapshot(root, events)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError):
            historical = {}

    for event in events:
        eid = event['event_id']; covered.append(eid)
        if eid in historical:
            continue
        if applied_event(event):
            applied += 1
            continue
        findings.append(finding('NOTICE_REVIEW_CANDIDATE', 'notices', eid, severity='P3',
                                status='SUSPECTED', path=base + 'roster_review_queue.json',
                                source_url=event.get('source_url'),
                                actual='unresolved candidate or unproven application of reviewed event',
                                expected='unique original event, reviewed identity and exact source-linked current fields'))
    c = assessed('notices', findings, count=len(covered), covered=covered,
                 note=('공시 큐 전체 ' + str(len(covered)) + '건; 현재 원문 출처·검수 사건 필드 적용 확인 ' +
                       str(applied) + '건. 12월 15일 검수 근거 일치 ' + str(len(historical)) +
                       '건(자유신분 ' + str(sum(n for k, n in historical.values() if k.startswith('free_'))) +
                       '명, 군 복무 ' + str(sum(n for k, n in historical.values() if k == 'military_season_only')) +
                       '명). 현재 등록·공개등급 자동 확정 아님'))
    return c


def run(root, *, live=False, core_tests=False, ui=False, master_input=None, previous=None, run_id=None):
    root = Path(root).resolve()
    commit = execute(['git', 'rev-parse', 'HEAD'], root).stdout.strip()
    checked = now_kst(); checks = []; all_local = []; loaded = []
    for slug in rules.SLUGS:
        base = f'data/competitions/{slug}/'
        try:
            config, data = rules.read(root, base + 'config.json'), rules.read(root, base + 'data.json')
            checks.extend([rules.matches(config, data, base + 'data.json'), rules.standings(config, data, base + 'data.json')])
            loaded.append((config, data, rules.read(root, base + 'rosters.json'), base + 'rosters.json'))
            all_local += rules.normalized_local(config, data)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            f = finding('INPUT_CONTRACT', 'matches:' + slug, slug, path=base, severity='P1', actual=type(exc).__name__)
            checks.append(check('matches:' + slug, 'FAIL', findings=[f], complete=False, note='입력 스키마 오류; 이후 비교 보류'))
    if len(loaded) == len(rules.SLUGS):
        checks.append(rules.competition_links(loaded))
    else:
        checks.append(check('competition-links', 'NOT VERIFIED', note='입력 오류가 있는 대회는 상호 연결 확정 보류'))
    try:
        catalog = execute(['node', 'scripts/quality_audit/catalog.cjs', str(root)], root, timeout=30)
        if catalog.returncode:
            raise ValueError('catalog unavailable')
        rows = json.loads(catalog.stdout)
        result, identities = rules.player_rows(rows, 'players:canonical', 'assets/js/player-search-v2.js')
        checks.append(result)
        for config, data, roster, path in loaded:
            checks.append(rules.rosters(config, data, roster, identities, path))
    except (OSError, ValueError, subprocess.TimeoutExpired):
        checks.append(check('players:canonical', 'NOT VERIFIED', note='공개 카탈로그 loader 실행 실패; 연결 검증 보류'))
    for path in rules.PLAYER_FILES:
        try:
            c, _ = rules.player_rows(rules.read(root, path), 'players:' + path, path)
            checks.append(c)
        except (OSError, ValueError, TypeError):
            checks.append(check('players:' + path, 'NOT VERIFIED', note='원장 입력 검증 실패'))
    try:
        inv, c = inventory(root); checks.append(c)
    except ImportError:
        inv = []; checks.append(check('workflow-safety', 'NOT VERIFIED', note='PyYAML 의존성 미설치'))
    checks.append(rules.paths_check(root))
    public_json = [p.relative_to(root).as_posix() for p in (root / 'data').rglob('*.json')]
    checks += rules.security(root, public_json)
    try:
        checks.append(notices(root))
    except (OSError, ValueError, KeyError, TypeError):
        checks.append(check('notices', 'NOT VERIFIED', note='공시 검수 큐/후속 검수 근거 접근 실패'))
    checks += drive_checks(all_local, master_input)
    checks += official_checks(all_local) if live else [check('official:live', 'NOT RUN', note='--live 미지정')]
    checks += deployed_checks(root, rules.SLUGS) if live else [check('deployed:live', 'NOT RUN', note='--live 미지정')]
    checks += regression(root) if core_tests else [check('regression', 'NOT RUN', note='--core-tests 미지정')]
    if ui:
        try:
            r = execute(['node', 'scripts/quality_audit/ui.cjs', str(root)], root, timeout=360)
            ui_rows = [json.loads(line) for line in r.stdout.splitlines() if line.strip()]
            checks += ui_rows
            if not any(c['id'] == 'ui:runner' for c in ui_rows):
                completed = r.returncode == 0 and len(ui_rows) == 72
                checks.append(check('ui:runner', 'PASS' if completed else 'NOT VERIFIED', count=len(ui_rows),
                                    note='72개 화면 검사 실행 상태. 각 화면의 결과와 구분', operational=True))
        except subprocess.TimeoutExpired as exc:
            output = exc.stdout.decode('utf-8', errors='replace') if isinstance(exc.stdout, bytes) else exc.stdout or ''
            for line in output.splitlines():
                try:
                    c = json.loads(line)
                    if c.get('id', '').startswith('ui:') and c.get('outcome') in {'PASS', 'FAIL', 'NOT VERIFIED'}:
                        checks.append(c)
                except ValueError:
                    continue
            checks.append(check('ui:runner', 'NOT VERIFIED', note='브라우저 전체 제한시간 초과; 완료된 화면의 결과만 보존', operational=True))
        except (OSError, ValueError):
            checks.append(check('ui:runner', 'NOT VERIFIED', note='Playwright/Chromium 실행 실패', operational=True))
    else:
        checks.append(check('ui:browser', 'NOT RUN', note='--ui 미지정; DOM 테스트 통과를 시각 검증으로 간주하지 않음'))
    checks += [check('drive:roster-full', 'NOT VERIFIED', note='선수 MASTER는 검수중. v1은 경기 MASTER 비교만 인증 adapter 제공'),
               check('sync:timestamps', 'NOT VERIFIED', note='Drive 수정 시각/commit 시각은 실제 배포 시각과 다름; 배포 manifest 미설정'),
               check('draft:live-admin-storage', 'NOT RUN', note='PR #199의 결과·신청자·지명권 기존 테스트는 regression으로 재사용. 운영 관리자 저장과 드래프트 화면 전체 시각 검수는 실행하지 않음'),
               check('security:release-enforcement', 'NOT VERIFIED', note='감사 gate 구현; required check/실제 배포 차단 연결은 승인 후 설정')]
    checks.append(check('audit:execution', 'PASS', covered=['runner'], note='점검 프로그램 실행 완료; 데이터 검증 결과와 구분'))
    registry, events = reconcile(checks, previous, at=checked, commit=commit, run_id=run_id)
    # Only sanitized state can be persisted as an artifact/cache in a public repository.
    safe_registry = dict(schema_version=1, findings={k: public_finding(v) for k, v in registry['findings'].items()},
                         operations=registry['operations'])
    public_checks = [{k: v for k, v in c.items() if k not in {'findings', 'covered_entities'}} for c in checks]
    report = dict(schema_version=1, checked_at=checked, github_sha=commit, mode='READ_ONLY',
                  checks=public_checks, findings=list(safe_registry['findings'].values()),
                  events=events, summary=dict(Counter(c['outcome'] for c in checks)),
                  inventory=inv, runtime={'openai_api_required': False, 'chatgpt_subscription_required': False,
                                          'audit_code_sha256': implementation_digest(root)})
    return report, safe_registry


def failure_report(kind, *, previous=None, run_id=None, commit='UNKNOWN'):
    # Never output exceptions, response bodies or credentials from a failed run.
    at = now_kst()
    f = finding('AUDIT_RUNTIME', 'audit:execution', 'runner', severity='P2',
                actual=kind, expected='completed read-only audit')
    checks = [check('audit:execution', 'NOT VERIFIED', findings=[f],
                    note='점검 프로그램 실행 실패. 서비스 데이터 오류로 분류하지 않음')]
    state, events = reconcile(checks, previous, at=at, commit=commit, run_id=run_id)
    state['findings'] = {k: public_finding(v) for k, v in state['findings'].items()}
    report = dict(schema_version=1, checked_at=at, github_sha=commit, mode='READ_ONLY',
                  checks=[{k: v for k, v in checks[0].items() if k not in {'findings', 'covered_entities'}}],
                  findings=list(state['findings'].values()), events=events, summary={'NOT VERIFIED': 1},
                  inventory=[], runtime={'openai_api_required': False, 'chatgpt_subscription_required': False})
    return report, state


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--root', default='.'); p.add_argument('--output', required=True)
    p.add_argument('--live', action='store_true'); p.add_argument('--core-tests', action='store_true')
    p.add_argument('--ui', action='store_true'); p.add_argument('--master-input')
    p.add_argument('--state'); p.add_argument('--run-id'); p.add_argument('--gate', action='store_true')
    a = p.parse_args()
    root, output = Path(a.root).resolve(), Path(a.output).resolve()
    if output.is_relative_to(root):
        p.error('output must be outside the repository')
    prev, failed = None, False
    try:
        prev = json.loads(Path(a.state).read_text()) if a.state and Path(a.state).exists() else None
        report, state = run(root, live=a.live, core_tests=a.core_tests, ui=a.ui,
                            master_input=a.master_input, previous=prev, run_id=a.run_id)
    except Exception as exc:
        failed = True
        report, state = failure_report(type(exc).__name__, run_id=a.run_id)
    data_gate_failed = a.gate and any(f['verification'] == 'CONFIRMED' and f['severity'] in {'P0', 'P1'} for f in report['findings'])
    report['gate'] = {'enforced': a.gate, 'outcome': ('NOT VERIFIED' if failed else
                     'NOT RUN' if not a.gate else 'FAIL' if data_gate_failed else 'PASS')}
    output.mkdir(parents=True, exist_ok=True)
    (output / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    (output / 'report.md').write_text(render_markdown(report), encoding='utf-8')
    (output / 'state.json').write_text(json.dumps(state, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'summary': report['summary'], 'findings': len(report['findings']),
                      'events': len(report['events']), 'mode': 'READ_ONLY'}, ensure_ascii=False))
    # Audit runtime/coverage failure is distinct from confirmed data defects.
    if failed:
        return 2
    if data_gate_failed:
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
