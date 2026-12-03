"""Versioned, fail-closed audit evidence. No deployment or production writes.

Only artifacts from one GitHub run and one immutable plan can be combined.
Checksums detect corruption; they are not a signature or a substitute for trusted
workflow provenance / repository protection. Missing evidence always blocks.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import resource
import shutil
import signal
import subprocess
import sys
import threading
import time

from .core import check, public_finding, reconcile, render_markdown, now_kst

VERSION = '2.0.0'
IDENTITY_KEYS = ('version', 'commit_sha', 'tree_sha', 'head_sha', 'base_sha',
                 'implementation_digest', 'manifest_digest', 'run_id', 'live')
OUTCOMES = {'PASS', 'FAIL', 'ERROR', 'NOT VERIFIED', 'NOT RUN'}


def utcnow():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def file_digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + '.tmp')
    with temp.open('wb') as handle:
        handle.write(canonical(value) + b'\n')
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temp, path)


def git(root, *args):
    return subprocess.run(['git', *args], cwd=root, text=True, capture_output=True,
                          check=True, timeout=30).stdout.strip()


def implementation_digest(root):
    root = Path(root)
    paths = sorted(set(list((root / 'scripts/quality_audit').glob('*.py')) +
                       list((root / 'scripts/quality_audit').glob('*.cjs')) +
                       list((root / 'scripts/quality_audit').glob('*.mjs')) +
                       list((root / 'scripts/quality_audit').glob('*.json')) +
                       list((root / 'config/quality-audit').glob('*.json')) +
                       list((root / 'tests').glob('*.py')) +
                       list((root / 'tests').glob('*.cjs')) +
                       list((root / 'tests').glob('*.mjs')) +
                       [p for p in (root / 'tests/fixtures').rglob('*') if p.is_file()] +
                       list((root / 'scripts').glob('*.py')) +
                       [root / 'scripts/quality_audit/requirements.txt',
                        root / '.github/workflows/kvl-quality-audit-v1.yml']))
    return digest([(p.relative_to(root).as_posix(), file_digest(p)) for p in paths])


def identity(plan):
    return {key: plan[key] for key in IDENTITY_KEYS}


def validate_manifest(stages):
    stage_ids = [s['id'] for s in stages]
    check_ids = [c for s in stages for c in s['check_ids']]
    if not stages or len(stage_ids) != len(set(stage_ids)) or not check_ids or len(check_ids) != len(set(check_ids)):
        raise ValueError('Invalid manifest cardinality')
    if any(not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,95}', s) for s in stage_ids):
        raise ValueError('Invalid stage ID')
    if any(not s['check_ids'] for s in stages):
        raise ValueError('Empty stage')


def make_plan(root, base_sha, run_id, head_sha=None, live=False):
    from .stages_v2 import manifest
    root = Path(root).resolve()
    if not re.fullmatch(r'[0-9a-f]{40}', base_sha):
        raise ValueError('Exact base SHA required')
    if git(root, 'status', '--porcelain', '--untracked-files=normal'):
        raise ValueError('Clean committed checkout required')
    commit = git(root, 'rev-parse', 'HEAD')
    head_sha = head_sha or commit
    if not re.fullmatch(r'[0-9a-f]{40}', head_sha):
        raise ValueError('Exact head SHA required')
    # Every result must cover the base and feature head, not an obsolete branch.
    git(root, 'merge-base', '--is-ancestor', base_sha, commit)
    git(root, 'merge-base', '--is-ancestor', head_sha, commit)
    stages = manifest(root)
    validate_manifest(stages)
    return dict(version=VERSION, commit_sha=commit, tree_sha=git(root, 'rev-parse', 'HEAD^{tree}'),
                head_sha=head_sha, base_sha=base_sha, implementation_digest=implementation_digest(root),
                manifest_digest=digest(stages), run_id=str(run_id), stages=stages,
                live=bool(live), created_at=utcnow())


def validate_plan(root, plan):
    from .stages_v2 import manifest
    validate_manifest(plan['stages'])
    if type(plan.get('live')) is not bool or plan['version'] != VERSION or digest(plan['stages']) != plan['manifest_digest']:
        raise ValueError('Plan version/digest mismatch')
    if manifest(Path(root)) != plan['stages']:
        raise ValueError('Implementation manifest mismatch')
    if (git(root, 'rev-parse', 'HEAD') != plan['commit_sha'] or
            git(root, 'rev-parse', 'HEAD^{tree}') != plan['tree_sha'] or
            implementation_digest(root) != plan['implementation_digest'] or
            git(root, 'status', '--porcelain', '--untracked-files=normal')):
        raise ValueError('Checkout identity mismatch')


def resource_sample(root, *, proc_root=Path('/proc'), cgroup_root=Path('/sys/fs/cgroup'), pid=None):
    """Numeric host/cgroup and live descendant metrics; no process identities.

    RUSAGE_CHILDREN reports only *reaped* children. Read the numeric stat fields
    of living descendants as well, so a running Node/Chromium process is visible
    before shutdown. RSS sums can double-count shared pages; cgroup memory is
    the independent container-wide measurement. Test roots never affect normal
    calls, which always use the current process and Linux pseudo-filesystems.
    """
    proc_root, cgroup_root = Path(proc_root), Path(cgroup_root)
    pid = os.getpid() if pid is None else pid
    own, children = resource.getrusage(resource.RUSAGE_SELF), resource.getrusage(resource.RUSAGE_CHILDREN)
    row = dict(at=utcnow(), cpu_user_seconds=own.ru_utime + children.ru_utime,
               cpu_system_seconds=own.ru_stime + children.ru_stime,
               self_maxrss_kib=own.ru_maxrss, child_maxrss_kib=children.ru_maxrss)
    try:
        row['disk_free_bytes'] = shutil.disk_usage(root).free
        row.update(zip(('load_1m', 'load_5m', 'load_15m'), os.getloadavg()))
    except (OSError, ValueError):
        pass
    stats = {}
    try:
        processes = [path for path in proc_root.iterdir() if path.name.isdigit()]
        row['process_count'] = len(processes)
        ticks, page_size = os.sysconf('SC_CLK_TCK'), os.sysconf('SC_PAGE_SIZE')
        for path in processes:
            try:
                # The parenthesized comm may contain spaces/parentheses. It is
                # discarded locally and never returned, printed, or persisted.
                fields = (path / 'stat').read_text().rpartition(') ')[2].split()
                stats[int(path.name)] = dict(parent=int(fields[1]), user=int(fields[11]) / ticks,
                    system=int(fields[12]) / ticks, threads=int(fields[17]),
                    vms=int(fields[20]), rss=int(fields[21]) * page_size)
            except (OSError, ValueError, IndexError):
                continue  # Processes may exit between enumeration and reading.
        tree = {pid} if pid in stats else set()
        while tree:
            added = {key for key, values in stats.items() if values['parent'] in tree} - tree
            if not added:
                break
            tree.update(added)
        descendants = tree - {pid}
        row.update(live_tree_process_count=len(tree), live_descendant_process_count=len(descendants),
                   live_tree_rss_bytes=sum(stats[key]['rss'] for key in tree),
                   live_descendant_rss_bytes=sum(stats[key]['rss'] for key in descendants),
                   live_tree_vms_bytes=sum(stats[key]['vms'] for key in tree),
                   live_tree_thread_count=sum(stats[key]['threads'] for key in tree),
                   live_descendant_cpu_user_seconds=sum(stats[key]['user'] for key in descendants),
                   live_descendant_cpu_system_seconds=sum(stats[key]['system'] for key in descendants))
        row['cpu_user_seconds_including_live_children'] = row['cpu_user_seconds'] + row['live_descendant_cpu_user_seconds']
        row['cpu_system_seconds_including_live_children'] = row['cpu_system_seconds'] + row['live_descendant_cpu_system_seconds']
    except (OSError, ValueError):
        pass
    try:
        for line in (proc_root / 'meminfo').read_text().splitlines():
            name, _, value = line.partition(':')
            key = {'MemTotal': 'host_memory_total_bytes', 'MemAvailable': 'host_memory_available_bytes',
                   'MemFree': 'host_memory_free_bytes', 'SwapTotal': 'host_swap_total_bytes',
                   'SwapFree': 'host_swap_free_bytes'}.get(name)
            if key:
                row[key] = int(value.split()[0]) * 1024
    except (OSError, ValueError, IndexError):
        pass
    for key, filename in [('cgroup_memory_bytes', 'memory.current'),
                          ('cgroup_memory_peak_bytes', 'memory.peak'),
                          ('cgroup_memory_limit_bytes', 'memory.max'),
                          ('cgroup_swap_bytes', 'memory.swap.current'),
                          ('cgroup_process_count', 'pids.current')]:
        try:
            row[key] = int((cgroup_root / filename).read_text())
        except (OSError, ValueError):
            pass  # Missing controller or unlimited "max" is not a numeric limit.
    for filename, prefix, allowed in [
        ('memory.events', 'cgroup_memory_event_', {'low', 'high', 'max', 'oom', 'oom_kill', 'oom_group_kill'}),
        ('cpu.stat', 'cgroup_cpu_', {'usage_usec', 'user_usec', 'system_usec', 'nr_periods', 'nr_throttled', 'throttled_usec'})]:
        try:
            for line in (cgroup_root / filename).read_text().splitlines():
                fields = line.split()
                if len(fields) == 2 and fields[0] in allowed:
                    row[prefix + fields[0]] = int(fields[1])
        except (OSError, ValueError):
            pass
    return row


def safe_check(row):
    """Preserve v1 rules/findings, exclude raw subprocess output and source rows."""
    outcome = row.get('outcome')
    if outcome not in OUTCOMES:
        raise ValueError('Unknown check outcome')
    result = {k: row[k] for k in ('id', 'outcome', 'count', 'complete', 'operational', 'note',
                                'started_at', 'finished_at', 'duration_seconds',
                                'source_url', 'source_checked_at', 'source_coverage', 'source_digest',
                                'final_time_semantics', 'compared_fields', 'source_failure_stage',
                                'retirement_verified_from_head', 'retirement_contract_id', 'retirement_manifest_sha256') if k in row}
    result['findings'] = [public_finding(f) for f in row.get('findings', [])]
    # Coverage is needed for the existing finding lifecycle. Private scopes use
    # opaque entity identities, never the original MASTER row identifiers.
    covered = row.get('covered_entities', [])
    if any(f.get('visibility') != 'PUBLIC' or f.get('redacted') for f in row.get('findings', [])) or row['id'].startswith('drive:'):
        result['covered_entities'] = []  # conservative: no inferred resolution
    else:
        result['covered_entities'] = covered
    evidence = row.get('evidence', {})
    result['evidence'] = {k: evidence[k] for k in ('exit_code', 'stdout_sha256', 'test_count',
                           'timed_out', 'incomplete_test_count', 'unverified_file_count', 'workflow_inventory',
                           'source_failure_stage',
                           'failed_test_identifiers', 'failed_test_identifiers_status', 'failed_test_identifiers_truncated',
                           'profile_total', 'profile_selected', 'profile_catalog_sha256',
                           'profile_selected_ids_sha256', 'profile_shard_index', 'profile_shard_count') if k in evidence}
    if row['id'] == 'drive:roster-full':
        from .roster_source_v2 import public_evidence
        result['evidence'] = public_evidence(evidence)
    elif row['id'] == 'sync:timestamps':
        from .sync_provenance_v2 import public_evidence
        result['evidence'] = public_evidence(evidence)
    return result


class Interrupted(BaseException):
    pass


def run_stage(root, plan, stage_id, output, master_input=None):
    from .stages_v2 import execute_stage
    root, output = Path(root).resolve(), Path(output).resolve()
    if output.is_relative_to(root):
        raise ValueError('Evidence must be outside checkout')
    output.mkdir(parents=True, exist_ok=True)
    for name in ('result.json', 'seal.json', 'checkpoint.json'):
        (output / name).unlink(missing_ok=True)
    validate_plan(root, plan)
    stage = next(s for s in plan['stages'] if s['id'] == stage_id)
    rows, telemetry, events = [], [], []
    started, clock, runtime_error = utcnow(), time.monotonic(), None
    lock = threading.RLock()
    stop = threading.Event()

    def checkpoint():
        atomic_json(output / 'checkpoint.json', dict(identity=identity(plan), stage_id=stage_id,
                    started_at=started, finished_at=None, execution_status='RUNNING', checks=rows,
                    telemetry=telemetry, events=events))

    def emit(row):
        with lock:
            if row['id'] not in stage['check_ids'] or any(c['id'] == row['id'] for c in rows):
                raise ValueError('Unexpected or duplicate check')
            row = safe_check(row)
            row.setdefault('started_at', started)
            row.setdefault('finished_at', utcnow())
            row.setdefault('duration_seconds', time.monotonic() - clock)
            rows.append(row)
            events.append(dict(event='check-finished', id=row['id'], outcome=row['outcome'], at=row['finished_at']))
            checkpoint()
            print(json.dumps({k: row[k] for k in ('id', 'outcome', 'duration_seconds')}, ensure_ascii=False), flush=True)

    def monitor():
        while not stop.wait(5):
            sample = resource_sample(root)
            with lock:
                telemetry.append(sample)
                # Flush metrics before checkpoint I/O: a host shutdown can skip
                # artifact upload, while these already-sent job logs survive.
                print(json.dumps({'stage': stage_id, 'event': 'heartbeat',
                                  'completed': len(rows), 'resources': sample}), flush=True)
                checkpoint()

    def interrupted(signum, frame):
        raise Interrupted()

    old_signals = {s: signal.signal(s, interrupted) for s in (signal.SIGTERM, signal.SIGINT)}
    telemetry.append(resource_sample(root))
    events.append(dict(event='stage-started', id=stage_id, at=started))
    checkpoint()
    thread = threading.Thread(target=monitor, daemon=True)
    thread.start()
    print(json.dumps({'stage': stage_id, 'event': 'started', 'resources': telemetry[0]}), flush=True)
    try:
        execute_stage(root, stage, emit, plan['base_sha'], live=plan['live'], master_input=master_input)
        validate_plan(root, plan)
    except (Exception, Interrupted) as exc:
        runtime_error = type(exc).__name__  # never exception text
    finally:
        stop.set()
        thread.join(timeout=6)
        for signum, handler in old_signals.items():
            signal.signal(signum, handler)
    missing = set(stage['check_ids']) - {c['id'] for c in rows}
    for key in sorted(missing):
        emit(check(key, 'NOT VERIFIED', complete=False, note='Stage interrupted or required result missing'))
    finished = utcnow()
    telemetry.append(resource_sample(root))
    print(json.dumps({'stage': stage_id, 'event': 'finished', 'resources': telemetry[-1]}), flush=True)
    events.append(dict(event='stage-finished', id=stage_id, at=finished))
    result = dict(identity=identity(plan), stage_id=stage_id, checks=rows, started_at=started,
                  finished_at=finished, duration_seconds=time.monotonic() - clock,
                  execution_status='ERROR' if runtime_error or missing else 'COMPLETE',
                  error_kind=runtime_error, telemetry=telemetry, events=events)
    atomic_json(output / 'result.json', result)
    atomic_json(output / 'seal.json', {'result_sha256': file_digest(output / 'result.json'),
                                     'checkpoint_sha256': file_digest(output / 'checkpoint.json')})
    # Data FAIL and execution failure remain distinct, both block the final gate.
    return 2 if runtime_error or missing else 1 if any(c['outcome'] != 'PASS' or not c['complete'] for c in rows) else 0


def aggregate(plan, bundles, current_base, job_results=None):
    """Pure verifier, used by synthetic tests and the only release decision path."""
    validate_manifest(plan['stages'])
    errors, rows, stages = [], [], []
    if plan.get('version') != VERSION or digest(plan['stages']) != plan.get('manifest_digest'):
        errors.append('PLAN_DIGEST')
    if current_base != plan['base_sha']:
        errors.append('BASE_CHANGED_OR_UNAVAILABLE')
    expected = {s['id']: s for s in plan['stages']}
    seen = set()
    for bundle in bundles:
        if bundle.get('corrupt'):
            errors.append('ARTIFACT_MISSING_OR_CORRUPT')
            continue
        result = bundle.get('result', {})
        sid = result.get('stage_id')
        if sid not in expected or sid in seen:
            errors.append('STAGE_DUPLICATE_OR_UNKNOWN')
            continue
        seen.add(sid)
        if canonical(result.get('identity')) != canonical(identity(plan)):
            errors.append('IDENTITY_MISMATCH')
        if result.get('execution_status') != 'COMPLETE' or result.get('error_kind') is not None or not valid_timing(result):
            errors.append('STAGE_INCOMPLETE')
        stage_rows = result.get('checks', [])
        ids = [c.get('id') for c in stage_rows]
        if Counter(ids) != Counter(expected[sid]['check_ids']):
            errors.append('CHECK_MISSING_DUPLICATE_OR_UNKNOWN')
        for c in stage_rows:
            if (c.get('outcome') not in OUTCOMES or type(c.get('count')) is not int or c['count'] < 0
                    or not isinstance(c.get('findings'), list) or type(c.get('complete')) is not bool):
                errors.append('CHECK_SCHEMA')
            if not valid_timing(c):
                errors.append('CHECK_TIMING')
        rows.extend(stage_rows)
        stages.append({k: result.get(k) for k in ('stage_id', 'execution_status', 'started_at', 'finished_at', 'duration_seconds', 'error_kind', 'telemetry')})
    if seen != set(expected):
        errors.append('STAGE_MISSING')
    if len({c.get('id') for c in rows}) != len(rows):
        errors.append('CHECK_DUPLICATE')
    if job_results is not None and (not job_results or any(v != 'success' for v in job_results.values())):
        errors.append('JOB_NOT_SUCCESS')
    raw_count = sum(len(s['check_ids']) for s in plan['stages'])
    derived = []
    # Preserve v1 aggregate IDs/lifecycle without replacing any atomic evidence.
    kinds = {s['kind'] for s in plan['stages']}
    if 'node-profile' in kinds:
        ids = [c for s in plan['stages'] if s['kind'] == 'node-profile' for c in s['check_ids']]
        selected = [c for c in rows if c.get('id') in ids]
        try:
            evidence = [c['evidence'] for c in selected]
            total = evidence[0]['profile_total']
            covered = (len(selected) == 8 and {e['profile_shard_index'] for e in evidence} == set(range(8)) and
                       type(total) is int and total >= 1842 and
                       len({e['profile_catalog_sha256'] for e in evidence}) == 1 and
                       all(re.fullmatch(r'[a-f0-9]{64}', e['profile_catalog_sha256']) for e in evidence) and
                       len({e['profile_selected_ids_sha256'] for e in evidence}) == 8 and
                       all(type(e['profile_shard_index']) is int and type(e['profile_shard_count']) is int and
                           type(e['profile_total']) is int and e['profile_total'] == total and e['profile_shard_count'] == 8 and
                           re.fullmatch(r'[a-f0-9]{64}', e['profile_selected_ids_sha256']) and
                           type(e['profile_selected']) is int and
                           e['profile_selected'] == (total + 7 - e['profile_shard_index']) // 8 for e in evidence) and
                       sum(e['profile_selected'] for e in evidence) == total)
        except (IndexError, KeyError, TypeError):
            covered = False
            total = 0
        if not covered:
            errors.append('PROFILE_PARTITION_INCOMPLETE')
        outcome = ('NOT VERIFIED' if not covered or any(c.get('complete') is not True for c in selected) else
                   'PASS' if all(c['outcome'] == 'PASS' for c in selected) else 'FAIL')
        row = check('regression:player-profile-coverage.test.mjs', outcome, count=total,
                    covered=['player-profile-coverage.test.mjs'],
                    note='All eight disjoint profile partitions; same full catalog digest and complete identity coverage')
        row.update(started_at=utcnow(), finished_at=utcnow(), duration_seconds=0)
        derived.append(row)
    if {'python', 'ui'} <= kinds:
        indexed = {c.get('id'): c for c in rows}
        for kind, key in [('python', 'regression:python'), ('ui', 'ui:runner')]:
            ids = [c for s in plan['stages'] if s['kind'] == kind for c in s['check_ids']]
            children = [indexed[c] for c in ids if c in indexed]
            completed = len(children) == len(ids) and all(c.get('complete') is True for c in children)
            outcome = ('NOT VERIFIED' if not completed else
                       'FAIL' if kind == 'python' and any(c['outcome'] != 'PASS' for c in children) else 'PASS')
            row = check(key, outcome, count=sum(c.get('count', 0) for c in children if type(c.get('count')) is int),
                        covered=['python'] if kind == 'python' else [], operational=True,
                        note='Derived from all required atomic child IDs; never replaces their results')
            row.update(started_at=utcnow(), finished_at=utcnow(), duration_seconds=0)
            derived.append(row)
        execution_errors = [e for e in errors if e != 'JOB_NOT_SUCCESS']
        row = check('audit:execution', 'PASS' if not execution_errors else 'NOT VERIFIED',
                    covered=['runner'], operational=True, note='All stage evidence assembled; separate from quality PASS')
        row.update(started_at=utcnow(), finished_at=utcnow(), duration_seconds=0)
        derived.append(row)
    rows.extend(derived)
    observed_count = len(rows)
    missing_ids = sorted({c for s in plan['stages'] for c in s['check_ids']} -
                         {c.get('id') for c in rows})
    # Make every missing required ID visible without claiming it was observed.
    # These timestamps describe aggregation, never an unexecuted test.
    for key in missing_ids:
        row = check(key, 'NOT VERIFIED', complete=False,
                    note='No accepted result for required ID; timestamps describe aggregation only')
        row.update(started_at=utcnow(), finished_at=utcnow(), duration_seconds=0,
                   timing_scope='aggregation-placeholder')
        rows.append(row)
    nonpass = [c.get('id') for c in rows if c.get('outcome') != 'PASS' or c.get('complete') is not True]
    if nonpass:
        errors.append('REQUIRED_CHECK_NOT_PASS')
    # A forged PASS cannot hide an explicit failing finding.
    if any(f.get('verification') in {'CONFIRMED', 'SUSPECTED', 'NOT VERIFIED'} for c in rows for f in c.get('findings', [])):
        errors.append('UNRESOLVED_FINDING')
    return dict(identity=identity(plan), outcome='PASS' if not errors else 'BLOCKED',
                execution_status='COMPLETE' if seen == set(expected) and not any(e in errors for e in
                    ('STAGE_INCOMPLETE', 'ARTIFACT_MISSING_OR_CORRUPT', 'IDENTITY_MISMATCH', 'CHECK_MISSING_DUPLICATE_OR_UNKNOWN', 'CHECK_SCHEMA', 'CHECK_TIMING')) else 'NOT VERIFIED',
                blockers=sorted(set(errors)), required_count=raw_count + len(derived),
                observed_count=observed_count, reported_count=len(rows), missing_ids=missing_ids,
                nonpass_ids=nonpass, checks=rows, stages=stages)


def valid_timing(row):
    duration = row.get('duration_seconds')
    if type(duration) not in (int, float) or not math.isfinite(duration) or duration < 0:
        return False
    try:
        start = datetime.fromisoformat(row['started_at'])
        end = datetime.fromisoformat(row['finished_at'])
        return start.tzinfo is not None and end.tzinfo is not None and start <= end
    except (ValueError, KeyError, TypeError):
        return False


def load_bundles(directory):
    result = []
    # One directory per stage; unexpected extra artifacts cannot be ignored.
    for folder in sorted(Path(directory).iterdir()):
        if folder.is_symlink() or not folder.is_dir():
            result.append({'corrupt': True})
            continue
        try:
            files = [folder / p for p in ('result.json', 'seal.json', 'checkpoint.json')]
            if any(p.is_symlink() or not p.is_file() or p.stat().st_size > 12_000_000 for p in files):
                raise ValueError('Invalid artifact file')
            seal = json.loads(files[1].read_text())
            if seal != {'result_sha256': file_digest(files[0]), 'checkpoint_sha256': file_digest(files[2])}:
                raise ValueError('Bad artifact digest')
            final = json.loads(files[0].read_text())
            checkpoint = json.loads(files[2].read_text())
            if (canonical(checkpoint.get('identity')) != canonical(final.get('identity')) or
                    checkpoint.get('stage_id') != final.get('stage_id') or
                    not isinstance(checkpoint.get('checks'), list) or
                    checkpoint['checks'] != final.get('checks') or
                    checkpoint.get('started_at') != final.get('started_at')):
                raise ValueError('Checkpoint contract mismatch')
            result.append({'result': final})
        except (OSError, ValueError, KeyError):
            result.append({'corrupt': True})
    return result


def write_report(plan, verified, output, previous=None):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    # Reusing an output path must not leave an old successful certificate behind
    # if the new report fails halfway through writing.
    (output / 'release-gate.json').unlink(missing_ok=True)
    # Reuse the legacy lifecycle, keeping private findings redacted and incomplete
    # coverage conservative. The v2 release gate is stricter than the old severity gate.
    rows = verified['checks']
    registry, events = reconcile(rows, previous, at=now_kst(), commit=plan['commit_sha'], run_id=plan['run_id'])
    registry['findings'] = {k: public_finding(v) for k, v in registry['findings'].items()}
    # Reconciliation deliberately retains unresolved findings when this run has
    # no exact coverage for their scope/entity. They must block the producer's
    # gate just as they block the downstream consumer; never resolve retired
    # scopes merely because all currently observed checks passed.
    blockers = set(verified['blockers'])
    if any(item.get('verification') != 'RESOLVED' for item in registry['findings'].values()):
        blockers.add('UNRESOLVED_FINDING')
    gate = dict(enforced=True, outcome='BLOCKED' if blockers else verified['outcome'],
                blockers=sorted(blockers))
    report = dict(schema_version=2, checked_at=now_kst(), github_sha=plan['commit_sha'], mode='READ_ONLY',
                  identity=identity(plan), checks=[{k: v for k, v in c.items() if k not in {'findings', 'covered_entities'}} for c in rows],
                  manifest=plan['stages'],
                  findings=list(registry['findings'].values()), events=events,
                  summary=dict(Counter(c['outcome'] for c in rows)),
                  inventory=next((c.get('evidence', {}).get('workflow_inventory', []) for c in rows if c['id'] == 'workflow-safety'), []),
                  gate=gate,
                  execution_status=verified['execution_status'], coverage={k: verified[k] for k in ('required_count', 'observed_count', 'reported_count', 'missing_ids', 'nonpass_ids')},
                  stages=verified['stages'], runtime={'openai_api_required': False, 'chatgpt_subscription_required': False,
                                                     'audit_code_sha256': plan['implementation_digest']})
    atomic_json(output / 'report.json', report)
    text = render_markdown(report).replace('KVL Quality Audit v1', 'KVL Quality Audit v2')
    text += '\n## 최종 게이트\n\n' + gate['outcome'] + '\n\n' + '\n'.join('- ' + b for b in gate['blockers']) + '\n'
    (output / 'report.md').write_text(text, encoding='utf-8')
    atomic_json(output / 'state.json', registry)
    atomic_json(output / 'report-seal.json', {p: file_digest(output / p) for p in ('report.json', 'report.md', 'state.json')})
    # No reusable PASS certificate unless the entire report was written and hashed.
    atomic_json(output / 'release-gate.json', dict(identity=identity(plan), outcome=gate['outcome'],
                report_seal_sha256=file_digest(output / 'report-seal.json'), blockers=gate['blockers']))
    return report


def write_failure_report(root, output, kind):
    """Even a missing plan/invalid evidence gets a clearly blocked final report."""
    from .runner import failure_report
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    (output / 'release-gate.json').unlink(missing_ok=True)
    try:
        commit = git(root, 'rev-parse', 'HEAD')
    except Exception:
        commit = 'UNKNOWN'
    report, state = failure_report(kind, commit=commit)
    report.update(schema_version=2, execution_status='NOT VERIFIED',
                  gate={'enforced': True, 'outcome': 'BLOCKED', 'blockers': [kind]})
    atomic_json(output / 'report.json', report)
    (output / 'report.md').write_text(render_markdown(report) + '\nFinal gate: BLOCKED\n')
    atomic_json(output / 'state.json', state)
    atomic_json(output / 'report-seal.json', {p: file_digest(output / p) for p in ('report.json', 'report.md', 'state.json')})
    atomic_json(output / 'release-gate.json', {'outcome': 'BLOCKED', 'blockers': [kind]})


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=('plan', 'stage', 'aggregate'))
    parser.add_argument('--root', default='.')
    parser.add_argument('--output', required=True)
    parser.add_argument('--base'); parser.add_argument('--head'); parser.add_argument('--run-id')
    parser.add_argument('--live', action='store_true'); parser.add_argument('--plan')
    parser.add_argument('--stage'); parser.add_argument('--artifacts'); parser.add_argument('--current-base')
    parser.add_argument('--job-results'); parser.add_argument('--state'); parser.add_argument('--master-input')
    args = parser.parse_args(argv)
    root, output = Path(args.root).resolve(), Path(args.output).resolve()
    if output.is_relative_to(root):
        parser.error('output must be outside repository')
    if args.command == 'plan':
        plan = make_plan(root, args.base, args.run_id or os.environ.get('GITHUB_RUN_ID', 'local'), args.head, args.live)
        atomic_json(output / 'plan.json', plan)
        matrix = {'include': [{'stage': s['id'], 'kind': s['kind']} for s in plan['stages']]}
        if os.environ.get('GITHUB_OUTPUT'):
            with open(os.environ['GITHUB_OUTPUT'], 'a') as handle:
                handle.write('matrix=' + json.dumps(matrix, separators=(',', ':')) + '\n')
        print(json.dumps({'stages': len(plan['stages']), 'checks': sum(len(s['check_ids']) for s in plan['stages']), 'identity': identity(plan)}))
        return 0
    if args.command == 'stage':
        plan = json.loads(Path(args.plan).read_text())
        return run_stage(root, plan, args.stage, output, args.master_input)
    (output / 'release-gate.json').unlink(missing_ok=True)
    try:
        plan = json.loads(Path(args.plan).read_text())
        validate_plan(root, plan)
        bundles = load_bundles(args.artifacts) if Path(args.artifacts).exists() else []
        verified = aggregate(plan, bundles, args.current_base, json.loads(args.job_results) if args.job_results else None)
        previous = json.loads(Path(args.state).read_text()) if args.state and Path(args.state).exists() else None
        report = write_report(plan, verified, output, previous)
    except Exception as exc:
        write_failure_report(root, output, type(exc).__name__)
        return 2
    print(json.dumps({'gate': report['gate'], 'execution_status': report['execution_status'], 'summary': report['summary']}))
    return 0 if report['gate']['outcome'] == 'PASS' else 1


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except Exception as exc:
        # Missing/corrupt plans or report-write errors fail even if aggregation
        # never starts. No old report is trusted by the workflow.
        print(json.dumps({'outcome': 'ERROR', 'error_kind': type(exc).__name__}), flush=True)
        raise SystemExit(2)
