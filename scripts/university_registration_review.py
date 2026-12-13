"""Read-only PR checks and explicitly dispatched 2026 development jobs.

The 207-row proposal is not the 229-row registry. Never import it into either
master. A historical batch is immutable. Only restore missing, pinned output.
"""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CONFIG = 'config/university/reviewed-2026-v1.json'
MASTER = 'data/master/player_master.json'
CURRENT = 'data/master/player_master_229_v2.json'
BRANCH = 'refs/heads/fix/university-registration-2026'
SCHOOLS = ('chosun', 'chungnam', 'gyeongsang', 'hanyang', 'honam', 'joongbu',
           'kyonggi', 'kyunghee', 'kyungil', 'mokpo', 'myongji', 'woosuk')
TASKS = ('skku', 'kyungil', 'univ', 'materialize')


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def path_at(root, relative):
    target = root / relative
    require(target.resolve() == target and target.is_relative_to(root), 'UNSAFE_PATH')
    return target


def read(root, relative):
    return path_at(root, relative).read_bytes()


def batch(key):
    return f'data/seed/player_master_registration_batch_{key}_2026_v1.json'


def fingerprint(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def validate_ids(rows):
    require(isinstance(rows, list) and rows, 'MASTER_SHAPE')
    for index, row in enumerate(rows, 1):
        system = row['system']
        require(system['player_id'] == f'KVL-P-{index:06d}', 'MASTER_ID_SEQUENCE')
        require((system['status'], system['data_confidence'], system['id_status'])
                == ('active', 'reviewed', 'permanent'), 'MASTER_REVIEW_STATUS')


def registration(root, key, spec):
    """Validate the specific reviewed block. Never truncate a later roster."""
    start, end = ((16, 32) if key == 'skku' else (78, 95))
    rule = spec['registration'][key]
    require((rule['start'], rule['end']) == (start, end), 'RANGE')
    old, current = [json.loads(read(root, f)) for f in (MASTER, CURRENT)]
    validate_ids(old)
    validate_ids(current)
    require(len(current) >= end, 'CURRENT_INCOMPLETE')
    # Project the reviewed v2 block, including later name corrections, into
    # the legacy shape. The original seed must not undo those corrections.
    block = []
    for row in current[start:end]:
        system = {k: v for k, v in row['system'].items()
                  if k not in ('data_scope', 'competition_level')}
        block.append(dict(system=system, **{k: row[k] for k in
                          ('identity', 'physical', 'links', 'source_ids')}))
    require(fingerprint(block) == rule['projection'], 'CURRENT_BLOCK_CHANGED')
    if len(old) >= end:
        require(fingerprint(old[start:end]) in (rule['previous'], rule['projection']),
                'REGISTERED_BLOCK_CHANGED')
        return {}
    require(len(old) == start and fingerprint(old) == rule['prior'], 'NOT_REVIEWED_PREFIX')
    combined = old + block
    validate_ids(combined)
    return {MASTER: (json.dumps(combined, ensure_ascii=False, separators=(',', ':')) + '\n').encode()}


def regenerate(root, key):
    # Retain the original builders. They run only in a disposable directory on
    # manual recovery. Neither a glob of arbitrary programs nor live data writes.
    name = ('build_university_player_master_batch.py' if key == 'univ'
            else f'materialize_{key}_player_batch.py')
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        (work / 'scripts').mkdir()
        (work / 'data/seed').mkdir(parents=True)
        if key == 'univ':
            for src in path_at(root, 'data/seed').glob('*.json'):
                require(src.is_file() and not src.is_symlink(), 'UNSAFE_SEED')
                shutil.copyfile(src, work / 'data/seed' / src.name)
        script = work / 'scripts' / name
        shutil.copyfile(path_at(root, 'scripts/' + name), script)
        subprocess.run([sys.executable, '-I', '-B', str(script)], cwd=work,
                       check=True, capture_output=True, timeout=25)
        return read(work, batch(key))


def plan(root, task, manual=False):
    require(task in TASKS, 'UNKNOWN_TASK')
    spec = json.loads(read(root, CONFIG))
    changes = {}
    for key in SCHOOLS if task == 'materialize' else (task,):
        dest = batch(key)
        file = path_at(root, dest)
        if file.exists():
            data = file.read_bytes()
        else:
            require(manual and task in ('materialize', 'univ'), 'MISSING_BATCH')
            data = changes[dest] = regenerate(root, key)
        require(sha256(data).hexdigest() == spec['batch'][key], 'BATCH_NOT_REVIEWED')
    if task in ('skku', 'kyungil'):
        changes = registration(root, task, spec)
        require(manual or not changes, 'REGISTRATION_PENDING')
    return changes


def authorize(env, head):
    require(env.get('GITHUB_REPOSITORY') == 'kvolleylab/kvolleylab'
            and env.get('GITHUB_REPOSITORY_ID') == '1267923840'
            and env.get('GITHUB_EVENT_NAME') == 'workflow_dispatch'
            and env.get('GITHUB_REF') == BRANCH
            and env.get('GITHUB_ACTOR_ID') == '293255989'
            and env.get('GITHUB_ACTOR') == env.get('GITHUB_TRIGGERING_ACTOR') == 'kvolleylab'
            and re.fullmatch('[0-9a-f]{40}', head)
            and env.get('GITHUB_SHA') == env.get('REVIEWED_SHA') == head,
            'MANUAL_SCOPE')


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT, timeout=45).decode().strip()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('task', choices=TASKS)
    parser.add_argument('--manual', action='store_true')
    args = parser.parse_args()
    if args.manual:
        authorize(os.environ, git('rev-parse', 'HEAD'))
        require(not git('status', '--porcelain'), 'DIRTY_CHECKOUT')
    changes = plan(ROOT, args.task, args.manual)
    if not changes:
        print(f'{args.task} verified. No registration or commit required.')
        return
    require(args.manual, 'READ_ONLY')
    for relative, content in changes.items():
        path_at(ROOT, relative).write_bytes(content)
    require(not plan(ROOT, args.task), 'INCOMPLETE')
    git('add', '--', *sorted(changes))
    require(set(git('diff', '--cached', '--name-only').splitlines()) == set(changes),
            'STAGED_SCOPE')
    git('-c', 'user.name=github-actions[bot]', '-c',
        'user.email=41898282+github-actions[bot]@users.noreply.github.com',
        'commit', '-m', 'Apply reviewed university batch ' + args.task)
    print(f'Prepared {len(changes)} reviewed file(s) on the development checkout.')


if __name__ == '__main__':
    main()
