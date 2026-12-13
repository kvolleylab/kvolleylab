"""Bounded v2 stages calling the v1 rules and unchanged regression suites.

This module never decides the release result. Every declared check is required;
the evidence/aggregation layer owns identity, completeness and final gating.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import selectors
import shutil
import signal
import subprocess
import sys
import tempfile
import time

from . import checks as rules
from .core import assessed, check, finding
from .draft_storage_v2 import draft_storage_check
from .export_gate import validate_changed
from .runner import CORE_TESTS, inventory, notices
from .retirement_v2 import committed_retirement_check
from .sources import deployed_checks, drive_checks, official_checks
from .roster_source_v2 import roster_source_check
from .sync_provenance_v2 import sync_timestamp_check

LIMITATIONS = {
    'drive:roster-full': ('NOT VERIFIED', '원장 입력 전체 대조의 실제 읽기/검수 결과로 판정'),
    'sync:timestamps': ('NOT VERIFIED', '원장 revision 및 실제 배포 증거로 판정'),
    'draft:live-admin-storage': ('NOT RUN', '운영 관리자 저장 검증은 실행하지 않음'),
    'security:release-enforcement': ('NOT VERIFIED', 'required check 및 실제 Pages 배포 차단 연결은 별도 운영 승인·검증 필요'),
}
OFFICIAL_IDS = ['official:main', 'official:female', 'official:ended',
                'official:observed', 'official:identity-coverage', 'official:full-season']


def manifest(root):
    """Deterministic complete inventory; new Python test files join automatically."""
    root = Path(root).resolve()
    data_ids = [name + ':' + slug for slug in rules.SLUGS for name in ('matches', 'standings')]
    data_ids += ['competition-links', 'players:canonical']
    data_ids += ['rosters:' + slug for slug in rules.SLUGS]
    data_ids += ['players:' + path for path in rules.PLAYER_FILES] + ['notices']
    stages = [
        dict(id='structure', kind='structure', check_ids=['workflow-safety', 'paths']),
        dict(id='data', kind='data', check_ids=data_ids),
        dict(id='security', kind='security', check_ids=['security:json', 'security:legacy-classification', 'security:retirement']),
        dict(id='drive', kind='drive', check_ids=['drive:cup', 'drive:league']),
        dict(id='official', kind='official', check_ids=OFFICIAL_IDS),
        dict(id='limitations', kind='limitations', check_ids=list(LIMITATIONS)),
        dict(id='exports', kind='exports', check_ids=['PUBLIC_VERIFIED_CHANGED_EXPORT']),
    ]
    for slug in rules.SLUGS:
        stages.append(dict(id='deployed-' + slug, kind='deployed', slug=slug,
                           check_ids=['deployed:' + slug]))
    ordinary = [x for x in CORE_TESTS if x not in {'player-profile-coverage.test.mjs', 'player-integration.test.mjs'}]
    for i in range(0, len(ordinary), 4):
        tests = ordinary[i:i + 4]
        stages.append(dict(id='node-' + str(i // 4 + 1).zfill(2), kind='node', tests=tests,
                           check_ids=['regression:' + x for x in tests]))
    # This suite's large baseline diff showed high memory use locally. Preserve
    # its independent evidence even when another test or runner fails.
    stages.append(dict(id='node-integration', kind='node', tests=['player-integration.test.mjs'],
                       check_ids=['regression:player-integration.test.mjs']))
    stages.append(dict(id='node-audit-safety', kind='node-browser', tests=['draft-audit-isolated-v2.test.mjs'],
                       check_ids=['regression:draft-audit-isolated-v2.test.mjs']))
    recovery_tests = ['player-source-corrections-v2.test.cjs', 'player-dob-recovery.test.cjs', 'player-national-pro-identity-collision.test.mjs',
                      'vleague-roster-profile-integration.test.cjs']
    stages.append(dict(id='node-player-recovery', kind='node', tests=recovery_tests,
                       check_ids=['regression:' + name for name in recovery_tests]))
    stages.append(dict(id='node-player-recovery-browser', kind='node-browser',
                       tests=['player-dob-recovery-browser-v1.cjs'],
                       check_ids=['regression:player-dob-recovery-browser-v1.cjs']))
    for index in range(8):
        stages.append(dict(id='node-profile-' + str(index), kind='node-profile',
                           tests=['player-profile-coverage.test.mjs'], profile_shard_index=index,
                           profile_shard_count=8,
                           check_ids=['regression:player-profile-coverage.test.mjs:shard:' + str(index)]))
    python_tests = sorted(p.name for p in (root / 'tests').glob('test_*.py'))
    nested = [p for p in (root / 'tests').rglob('test_*.py') if p.parent != root / 'tests']
    if nested:
        # v1 unittest discover can recurse into packages. Refuse incomplete
        # inventory until those package semantics are explicitly represented.
        raise ValueError('Nested Python discovery requires an explicit manifest adapter')
    for i in range(0, len(python_tests), 6):
        tests = python_tests[i:i + 6]
        stages.append(dict(id='python-' + str(i // 6 + 1).zfill(2), kind='python', tests=tests,
                           check_ids=['regression:python:' + x for x in tests]))
    # --list loads no browser/dependency and is the same selection used by ui.cjs.
    proc = subprocess.run(['node', 'scripts/quality_audit/ui.cjs', str(root), '--list'],
                          cwd=root, text=True, capture_output=True, timeout=15, check=True)
    ui = json.loads(proc.stdout)
    for width in (1180, 390, 360):
        targets = [x for x in ui if x['viewport'] == width]
        if len(targets) != 24 or len({x['id'] for x in targets}) != 24:
            raise ValueError('UI inventory must retain 24 original targets at each width')
        # Actual Chromium completed all 24 targets per width in 10-12 seconds.
        # Preserve each of the same 72 IDs while avoiding 15 browser installs.
        stages.append(dict(id=f'ui-{width}', kind='ui', viewport=width,
                           start=0, count=24, check_ids=[x['id'] for x in targets]))
    ids = [x for stage in stages for x in stage['check_ids']]
    if len(ids) != len(set(ids)) or len(CORE_TESTS) != len(set(CORE_TESTS)) or not python_tests:
        raise ValueError('Duplicate or empty check inventory')
    return stages


def _stamp():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')


def _timed(emit, function, *args, **kwargs):
    started, clock = _stamp(), time.monotonic()
    result = function(*args, **kwargs)
    for row in result if isinstance(result, list) else [result]:
        row.setdefault('started_at', started)
        row.setdefault('finished_at', _stamp())
        row.setdefault('duration_seconds', round(time.monotonic() - clock, 6))
        emit(row)


def _unverified(scope, note, **extra):
    return check(scope, 'NOT VERIFIED', note=note, operational=True, **extra)


def _local(root):
    local = []
    for slug in rules.SLUGS:
        base = f'data/competitions/{slug}/'
        config = rules.read(root, base + 'config.json')
        local += rules.normalized_local(config, rules.read(root, base + 'data.json'))
    return local


def _data(root, emit):
    loaded = []
    for slug in rules.SLUGS:
        base = f'data/competitions/{slug}/'
        try:
            config, data = rules.read(root, base + 'config.json'), rules.read(root, base + 'data.json')
            # Input identity is part of the existing contract, not a new ID.
            if config['slug'] != slug:
                raise ValueError('Unexpected competition input')
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            f = finding('INPUT_CONTRACT', 'matches:' + slug, slug, path=base,
                        severity='P1', actual=type(exc).__name__)
            emit(check('matches:' + slug, 'FAIL', findings=[f], complete=False,
                       note='입력 스키마 오류; 비교 보류'))
            emit(_unverified('standings:' + slug, '대회 입력 스키마 미검증'))
            continue
        for label, function in [('matches', rules.matches), ('standings', rules.standings)]:
            try:
                _timed(emit, function, config, data, base + 'data.json')
            except (ValueError, KeyError, TypeError, AttributeError):
                emit(_unverified(label + ':' + slug, '대회 검사 입력 스키마 미검증'))
        try:
            roster = rules.read(root, base + 'rosters.json')
        except (OSError, ValueError, TypeError):
            roster = None
        loaded.append((config, data, roster, base + 'rosters.json'))
    if len(loaded) == len(rules.SLUGS):
        try:
            _timed(emit, rules.competition_links, loaded)
        except (ValueError, KeyError, TypeError, AttributeError):
            emit(_unverified('competition-links', '대회 연결 입력 스키마 미검증'))
    else:
        emit(_unverified('competition-links', '입력 오류가 있는 대회는 상호 연결 확정 보류'))
    identities = None
    started, clock = _stamp(), time.monotonic()
    try:
        proc = subprocess.run(['node', 'scripts/quality_audit/catalog.cjs', str(root)],
                              cwd=root, text=True, capture_output=True, timeout=30)
        if proc.returncode:
            raise ValueError('Catalog unavailable')
        result, identities = rules.player_rows(json.loads(proc.stdout), 'players:canonical',
                                               'assets/js/player-search-v2.js')
    except (OSError, ValueError, subprocess.TimeoutExpired, TypeError, KeyError) as exc:
        result = _unverified('players:canonical', '공개 카탈로그 loader 실행 실패: ' + type(exc).__name__)
    result.update(started_at=started, finished_at=_stamp(), duration_seconds=round(time.monotonic() - clock, 6))
    emit(result)
    by_slug = {config['slug']: (config, data, roster, path) for config, data, roster, path in loaded}
    for slug in rules.SLUGS:
        if identities is None or slug not in by_slug:
            emit(_unverified('rosters:' + slug, '카탈로그 또는 대회 입력 미검증; 명단 연결 검사 보류'))
            continue
        config, data, roster, path = by_slug[slug]
        if roster is None:
            emit(_unverified('rosters:' + slug, '명단 원본 입력 미검증'))
            continue
        try:
            _timed(emit, rules.rosters, config, data, roster, identities, path)
        except (ValueError, KeyError, TypeError, AttributeError):
            emit(_unverified('rosters:' + slug, '명단 입력 스키마 미검증'))
    for path in rules.PLAYER_FILES:
        try:
            _timed(emit, lambda: rules.player_rows(rules.read(root, path), 'players:' + path, path)[0])
        except (OSError, ValueError, TypeError):
            emit(_unverified('players:' + path, '원장 입력 검증 실패'))
    try:
        _timed(emit, notices, root)
    except (OSError, ValueError, KeyError, TypeError):
        emit(_unverified('notices', '공시 검수 큐/후속 검수 근거 접근 실패'))


def _test_env():
    allowed = {'PATH', 'HOME', 'LANG', 'LC_ALL', 'LC_CTYPE', 'TZ', 'TMPDIR',
               'KVL_JSDOM_PATH', 'KVL_PLAYWRIGHT_PATH', 'PLAYWRIGHT_BROWSERS_PATH',
               'SYSTEMROOT', 'LD_LIBRARY_PATH'}
    return {**{k: v for k, v in os.environ.items() if k in allowed},
            'PYTHONDONTWRITEBYTECODE': '1',
            # Synthetic fixtures snapshot every file, including Git metadata.
            # Avoid asynchronous maintenance racing those snapshots; never
            # change repository/global Git config or the test assertions.
            'GIT_CONFIG_COUNT': '2',
            'GIT_CONFIG_KEY_0': 'maintenance.auto', 'GIT_CONFIG_VALUE_0': 'false',
            'GIT_CONFIG_KEY_1': 'gc.auto', 'GIT_CONFIG_VALUE_1': '0'}


@contextmanager
def isolated_checkout(root):
    """Copy only tracked working bytes; isolate git metadata, share read-only objects.

    The .git directory, previous reports and local private files are not copied.
    A local shared clone keeps historical ``git show`` available without remote
    credentials. Tests may write only in the temporary checkout.
    """
    root = Path(root).resolve()
    with tempfile.TemporaryDirectory(prefix='kvl-audit-v2-tests-') as temporary:
        checkout = Path(temporary) / 'repo'
        subprocess.run(['git', 'clone', '--shared', '--no-checkout', '--no-hardlinks',
                        str(root), str(checkout)], check=True, capture_output=True, timeout=30)
        subprocess.run(['git', 'remote', 'remove', 'origin'], cwd=checkout,
                       check=True, capture_output=True, timeout=10)
        proc = subprocess.run(['git', 'ls-files', '-z'], cwd=root, check=True, capture_output=True, timeout=10)
        for rel in proc.stdout.decode().split('\0'):
            if not rel:
                continue
            source, target = root / rel, checkout / rel
            if source.is_symlink():
                # Do not let a tracked link escape the isolated tree.
                raise ValueError('Symlink in regression checkout')
            if not source.is_file():
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
        yield checkout


def _bounded_command(command, root, timeout, on_line=None, profile_shard=None):
    """Read streams continuously; preserve only digest and bounded summary tail."""
    clock = time.monotonic()
    digest, tail, line_buffer, markers = hashlib.sha256(), bytearray(), bytearray(), set()
    environment = _test_env()
    if profile_shard is not None:
        index, count = profile_shard
        if type(index) is not int or type(count) is not int or count != 8 or not 0 <= index < count:
            raise ValueError('Invalid profile shard')
        environment.update(KVL_AUDIT_PROFILE_SHARD_INDEX=str(index), KVL_AUDIT_PROFILE_SHARD_COUNT=str(count))
    process = subprocess.Popen(command, cwd=root, env=environment, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, start_new_session=True)
    timed_out, tail_truncated = False, False
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            while selector.get_map():
                if time.monotonic() - clock > timeout:
                    timed_out = True
                    os.killpg(process.pid, signal.SIGKILL)
                    break
                for key, _ in selector.select(timeout=.1):
                    part = os.read(key.fileobj.fileno(), 65536)
                    if not part:
                        selector.unregister(key.fileobj)
                        continue
                    digest.update(part)
                    tail.extend(part)
                    if len(tail) > 262144:
                        tail_truncated = True
                        del tail[:-262144]
                    for marker in (b'MODULE_NOT_FOUND', b'ERR_MODULE_NOT_FOUND', b'fatal: path',
                                   b'fatal: bad object', b'fatal: invalid object name'):
                        if marker in tail:
                            markers.add(marker.decode())
                    if on_line:
                        line_buffer.extend(part)
                        if len(line_buffer) > 4_000_000:
                            raise ValueError('UI output line exceeds limit')
                        while b'\n' in line_buffer:
                            line, _, remaining = line_buffer.partition(b'\n')
                            line_buffer = bytearray(remaining)
                            if line.strip():
                                on_line(line.decode('utf-8'))
            process.wait(timeout=10)
        if on_line and line_buffer.strip() and not timed_out:
            on_line(line_buffer.decode('utf-8'))
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=10)
        if process.stdout:
            process.stdout.close()
    return dict(exit_code=process.returncode, timed_out=timed_out,
                stdout_sha256=digest.hexdigest(), tail=tail.decode('utf-8', errors='replace'),
                tail_truncated=tail_truncated, dependency_error=bool(markers))


def failure_identifiers(tail, *, is_node, tail_truncated=False):
    """Extract only static unittest identifiers or TAP ordinals, never names/data.

    Dynamic subTest arguments, TAP titles, assertion messages, and tracebacks
    are deliberately excluded. The bounded output may not contain every
    failure; absence is explicitly recorded as missing evidence.
    """
    encoded = tail.encode('utf-8')
    truncated = tail_truncated or len(encoded) > 262144
    text = encoded[-262144:].decode('utf-8', errors='replace')
    identifiers = []
    if is_node:
        candidates = ('tap:' + item for item in
            re.findall(r'^[ \t]*not ok ([1-9][0-9]{0,9})(?=[ \t]|$)', text, re.M))
    else:
        identifier = r'[A-Za-z_][A-Za-z_0-9]*'
        headers = re.findall(
            rf'^(?:FAIL|ERROR): ({identifier}) \(({identifier}(?:\.{identifier}){{2,}})\)(?:[ \t].*)?$',
            text, re.M)
        candidates = (path for method, path in headers
                      if path.rsplit('.', 1)[-1] == method and len(path) <= 512)
    for value in candidates:
        if len(identifiers) == 100:
            truncated = True
            break
        identifiers.append(value)
    return {'failed_test_identifiers': identifiers,
            'failed_test_identifiers_status': 'CAPTURED' if identifiers else 'NOT CAPTURED',
            'failed_test_identifiers_truncated': bool(truncated)}


def _regression(root, stage, emit):
    with isolated_checkout(root) as checkout:
        for test, scope in zip(stage['tests'], stage['check_ids']):
            started, clock = _stamp(), time.monotonic()
            try:
                is_node = stage['kind'] in {'node', 'node-profile', 'node-browser'}
                if is_node:
                    command = ['node', '--experimental-vm-modules', '--test', '--test-reporter=tap', 'tests/' + test]
                    timeout = 240 if test == 'player-profile-coverage.test.mjs' else 90
                else:
                    command = [sys.executable, '-B', '-m', 'unittest', 'discover', '-s', 'tests', '-p', test]
                    timeout = 90
                if stage['kind'] == 'node-profile':
                    # Remove the historical committed output before execution so
                    # a failed process cannot reuse a stale success report.
                    profile_report = checkout / 'docs/validation/player-identity-20261024/profile-coverage.json'
                    profile_report.unlink(missing_ok=True)
                    run = _bounded_command(command, checkout, timeout,
                        profile_shard=(stage['profile_shard_index'], stage['profile_shard_count']))
                else:
                    run = _bounded_command(command, checkout, timeout)
                pattern = r'^# tests (\d+)' if is_node else r'Ran (\d+) tests?'
                count_match = re.search(pattern, run['tail'], re.M)
                count = int(count_match[1]) if count_match else 0
                incomplete_pattern = (r'^# (?:skipped|todo|cancelled) (\d+)' if is_node
                                      else r'(?:skipped|expected failures)=(\d+)')
                incomplete_count = sum(int(x) for x in re.findall(incomplete_pattern, run['tail'], re.M))
                if run['timed_out'] or run['dependency_error']:
                    row = _unverified(scope, '회귀 실행 시간 초과' if run['timed_out'] else '의존성·과거 기준 파일 또는 테스트 하네스 접근 실패')
                elif run['exit_code'] < 0:
                    row = _unverified(scope, '회귀 하위 프로세스 종료 신호; 코드 결함으로 확정하지 않음')
                elif incomplete_count:
                    row = _unverified(scope, '건너뜀·TODO·취소·예상 실패 검사 존재; 전체 회귀 PASS 불가', count=count)
                elif run['exit_code'] == 0 and count > 0:
                    row = check(scope, 'PASS', count=count, covered=[test], note='기존 테스트 파일을 격리 복사본에서 그대로 실행')
                else:
                    row = assessed(scope, [finding('REGRESSION_FAILED', scope, test, severity='P2',
                        path='tests/' + test, actual=run['exit_code'], expected='exit 0 and nonempty suite')],
                        count=count, covered=[test], note='기존 회귀 실패 또는 빈 검사 묶음; 배포 차단')
                row['evidence'] = {k: run[k] for k in ('exit_code', 'stdout_sha256', 'timed_out')}
                row['evidence']['incomplete_test_count'] = incomplete_count
                row['evidence'].update(failure_identifiers(run['tail'], is_node=is_node,
                    tail_truncated=run.get('tail_truncated', False)))
                if stage['kind'] == 'node-profile' and not run['timed_out'] and run['exit_code'] >= 0:
                    payload = json.loads(profile_report.read_text())
                    profile = payload['audit_profile_shard']
                    for field in ('profile_total', 'profile_selected', 'profile_shard_index', 'profile_shard_count'):
                        if type(profile.get(field)) is not int or profile[field] < 0:
                            raise ValueError('Invalid profile coverage count')
                    for field in ('profile_catalog_sha256', 'profile_selected_ids_sha256'):
                        if not re.fullmatch(r'[a-f0-9]{64}', profile.get(field, '')):
                            raise ValueError('Invalid profile coverage digest')
                    index, shards, total, selected = (profile[k] for k in
                        ('profile_shard_index', 'profile_shard_count', 'profile_total', 'profile_selected'))
                    if (index != stage['profile_shard_index'] or shards != 8 or total < 1842 or
                            selected != len(range(index, total, shards)) or payload['checked'] != selected):
                        raise ValueError('Profile coverage does not match required partition')
                    if row['outcome'] == 'PASS' and payload.get('failures') != []:
                        raise ValueError('Profile process and assertion report disagree')
                    row['evidence'].update({key: profile[key] for key in
                        ('profile_total', 'profile_selected', 'profile_shard_index', 'profile_shard_count',
                         'profile_catalog_sha256', 'profile_selected_ids_sha256')})
            except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
                row = _unverified(scope, '회귀 실행 환경 실패: ' + type(exc).__name__)
            row.update(started_at=started, finished_at=_stamp(), duration_seconds=round(time.monotonic() - clock, 6))
            emit(row)


def execute_stage(root, stage, emit, base_sha, live=False, master_input=None):
    """Execute one manifest stage; emit each check immediately without raw logs."""
    root = Path(root).resolve()
    kind = stage['kind']
    if kind == 'structure':
        def inspect_workflows():
            rows, result = inventory(root)
            safe = []
            for row in rows:
                public = {key: row[key] for key in ('path', 'name', 'events', 'schedule', 'permissions', 'job_permissions',
                                                  'source_sha256', 'run_step_count', 'run_steps_sha256', 'syntax', 'line')
                          if key in row}
                public['command_count'] = len(row.get('commands', []))
                public['commands_sha256'] = hashlib.sha256(json.dumps(row.get('commands', []),
                    ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()
                safe.append(public)
            result['evidence'] = {'workflow_inventory': safe}
            return result
        _timed(emit, inspect_workflows)
        _timed(emit, rules.paths_check, root)
    elif kind == 'data':
        _data(root, emit)
    elif kind == 'security':
        _timed(emit, committed_retirement_check, root)
        paths = sorted(p.relative_to(root).as_posix() for p in (root / 'data').rglob('*.json'))
        _timed(emit, rules.security, root, paths)
    elif kind == 'drive':
        _timed(emit, drive_checks, _local(root), master_input)
    elif kind == 'official':
        if not live:
            for scope in stage['check_ids']:
                emit(_unverified(scope, '공식 출처 읽기 미실행; 부분 실행으로 전체 PASS 불가'))
        else:
            started, clock = _stamp(), time.monotonic()
            rows = official_checks(_local(root))
            if not any(row['id'] == 'official:identity-coverage' for row in rows):
                # Successful absence of conflicts, not an assumed missing result.
                outcome = 'PASS' if all(r['outcome'] == 'PASS' for r in rows[:3]) else 'NOT VERIFIED'
                rows.append(check('official:identity-coverage', outcome, note='기존 공식 관측의 상충·미연결 건수 검사'))
            for row in rows:
                row.update(started_at=started, finished_at=_stamp(), duration_seconds=round(time.monotonic() - clock, 6),
                           timing_scope='official-stage')
                emit(row)
    elif kind == 'deployed':
        if live:
            _timed(emit, deployed_checks, root, [stage['slug']])
        else:
            emit(_unverified(stage['check_ids'][0], '운영 데이터 읽기 미실행; 배포 검증으로 간주하지 않음'))
    elif kind == 'limitations':
        for scope, (outcome, note) in LIMITATIONS.items():
            if scope == 'drive:roster-full':
                _timed(emit, roster_source_check, root, live=live)
            elif scope == 'draft:live-admin-storage':
                _timed(emit, draft_storage_check, root, live=live)
            elif scope == 'sync:timestamps':
                _timed(emit, sync_timestamp_check, root, base_sha, live=live)
            else:
                emit(check(scope, outcome, note=note))
    elif kind == 'exports':
        if not re.fullmatch(r'[a-f0-9]{40}', base_sha):
            raise ValueError('Exact base SHA required')
        proc = subprocess.run(['git', 'diff', '--name-only', '--diff-filter=ACMR', base_sha + '...HEAD'],
                              cwd=root, text=True, capture_output=True, check=True, timeout=30)
        manifest_data = rules.read(root, 'scripts/quality_audit/public-review-manifest.json')['files']
        failures = validate_changed(root, proc.stdout.splitlines(), manifest_data)
        # File names/values from an unreviewed export are not exposed.
        row = check('PUBLIC_VERIFIED_CHANGED_EXPORT', 'FAIL' if failures else 'PASS',
                    count=len(proc.stdout.splitlines()), note='변경 공개 JSON의 PUBLIC+VERIFIED 및 SHA-256 근거 검사')
        row['evidence'] = {'unverified_file_count': len(failures)}
        emit(row)
    elif kind in {'node', 'node-profile', 'node-browser', 'python'}:
        _regression(root, stage, emit)
    elif kind == 'ui':
        command = ['node', 'scripts/quality_audit/ui.cjs', str(root), '--viewport', str(stage['viewport']),
                   '--start', str(stage['start']), '--count', str(stage['count'])]
        expected, seen, outcomes = set(stage['check_ids']), set(), []
        def receive(line):
            row = json.loads(line)
            if row.get('id') not in expected or row['id'] in seen:
                raise ValueError('Unexpected or duplicate UI result')
            seen.add(row['id'])
            outcomes.append(row.get('outcome'))
            emit(row)
        run = _bounded_command(command, root, 90, on_line=receive)
        # A killed/incomplete process cannot fabricate completed checks. The root
        # evidence layer sees absent expected IDs and blocks the aggregate.
        expected_exit = 2 if 'NOT VERIFIED' in outcomes else 1 if any(x != 'PASS' for x in outcomes) else 0
        if run['timed_out'] or run['exit_code'] != expected_exit or seen != expected:
            raise RuntimeError('UI execution incomplete')
    else:
        raise ValueError('Unknown stage kind')
