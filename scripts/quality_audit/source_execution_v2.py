"""Opt-in authenticated stages on an owner-reviewed, immutable PR merge tree.

No token is minted here. Automatic PR/push/schedule runs never request source
credentials. The repository administrator pins the approved workflow commit in
a repository variable; an input alone cannot grant authority. All check IDs and
the original evidence identity remain unchanged when execution is partitioned.
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess

REPOSITORY = 'kvolleylab/kvolleylab'
OWNER = 'kvolleylab'
PRIVATE_STAGES = {'drive': 'drive', 'limitations': 'limitations'}


def require(value, code):
    if not value:
        raise ValueError(code)


def requested(env):
    flag = env.get('KVL_PRIVATE_SOURCES', 'false')
    require(flag in ('true', 'false'), 'SOURCE_MODE_INVALID')
    return flag == 'true'


def authority(env):
    """Check action-owned identity against independently configured approval."""
    require(requested(env), 'SOURCE_MODE_NOT_REQUESTED')
    require(env.get('GITHUB_EVENT_NAME') == 'workflow_dispatch', 'SOURCE_EVENT_DENIED')
    require(env.get('GITHUB_REPOSITORY') == REPOSITORY, 'SOURCE_REPOSITORY_DENIED')
    require(env.get('GITHUB_ACTOR') == OWNER and env.get('GITHUB_TRIGGERING_ACTOR') == OWNER,
            'SOURCE_ACTOR_DENIED')
    sha = env.get('KVL_REVIEWED_SHA', '')
    require(re.fullmatch(r'[0-9a-f]{40}', sha), 'SOURCE_REVIEW_SHA_INVALID')
    require(sha == env.get('KVL_APPROVED_SHA') == env.get('GITHUB_SHA') == env.get('GITHUB_WORKFLOW_SHA'),
            'SOURCE_REVIEW_SHA_MISMATCH')
    ref = env.get('GITHUB_REF', '')
    require(ref.startswith('refs/heads/') and len(ref) > len('refs/heads/'), 'SOURCE_REF_DENIED')
    require(env.get('GITHUB_WORKFLOW_REF') == REPOSITORY + '/.github/workflows/kvl-quality-audit-v1.yml@' + ref,
            'SOURCE_WORKFLOW_DENIED')
    require(re.fullmatch(r'[1-9][0-9]{0,7}', env.get('KVL_AUDIT_PR', '')), 'SOURCE_PR_INVALID')
    require(env.get('KVL_LIVE') == 'true', 'SOURCE_LIVE_REQUIRED')
    return sha


def git(root, *args):
    return subprocess.run(['git', *args], cwd=root, check=True, capture_output=True,
                          text=True, timeout=30).stdout.strip()


def preflight(root, env, *, plan=None):
    sha = authority(env)
    require(not git(root, 'status', '--porcelain', '--untracked-files=normal'), 'SOURCE_DIRTY_CHECKOUT')
    commit = git(root, 'rev-parse', 'HEAD')
    parents = git(root, 'show', '-s', '--format=%P', 'HEAD').split()
    require(len(parents) == 2 and parents[1] == sha, 'SOURCE_MERGE_PARENTS')
    require(git(root, 'rev-parse', 'HEAD^{tree}') == git(root, 'rev-parse', sha + '^{tree}'),
            'SOURCE_UNREVIEWED_MERGE_TREE')
    # Fixed remote/ref; no URL, command, token or arbitrary source path input.
    current = git(root, 'ls-remote', 'origin', 'refs/heads/main').split()
    require(len(current) == 2 and current == [parents[0], 'refs/heads/main'], 'SOURCE_BASE_MOVED')
    merge = git(root, 'ls-remote', 'origin', 'refs/pull/' + env['KVL_AUDIT_PR'] + '/merge').split()
    require(merge == [commit, 'refs/pull/' + env['KVL_AUDIT_PR'] + '/merge'], 'SOURCE_PR_MERGE_MOVED')
    if plan is not None:
        from .pipeline_v2 import validate_plan
        validate_plan(root, plan)
        require(plan['head_sha'] == sha and plan['base_sha'] == parents[0] and plan['live'] is True,
                'SOURCE_PLAN_MISMATCH')
    return {'head_sha': sha, 'commit_sha': commit, 'base_sha': parents[0]}


def matrices(plan, enabled):
    from .pipeline_v2 import validate_manifest
    require(type(enabled) is bool, 'SOURCE_MODE_INVALID')
    stages = plan['stages']
    validate_manifest(stages)
    ids = [s['id'] for s in stages]
    require(len(ids) == len(set(ids)), 'SOURCE_DUPLICATE_STAGE')
    selected = [s for s in stages if s['id'] in PRIVATE_STAGES]
    require({s['id']: s['kind'] for s in selected} == PRIVATE_STAGES, 'SOURCE_STAGE_SCOPE_CHANGED')
    def matrix(rows):
        return {'include': [{'stage': s['id'], 'kind': s['kind']} for s in rows]}
    ordinary = [s for s in stages if not enabled or s['id'] not in PRIVATE_STAGES]
    require(set(s['id'] for s in ordinary) | (set(PRIVATE_STAGES) if enabled else set()) == set(ids),
            'SOURCE_STAGE_MISSING')
    return matrix(ordinary), matrix(selected)


def job_results(env):
    """Only an explicitly unused credential job may be omitted from aggregation."""
    results = json.loads(env['KVL_JOB_RESULTS'])
    require(set(results) == {'plan', 'checks', 'sources'}, 'SOURCE_JOB_SET')
    if not requested(env):
        require(results.pop('sources') == 'skipped', 'SOURCE_UNEXPECTED_JOB')
    return results


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=('preflight', 'partition', 'job-results'))
    parser.add_argument('--root', default='.')
    parser.add_argument('--plan')
    args = parser.parse_args(argv)
    try:
        if args.command == 'job-results':
            print(json.dumps(job_results(os.environ), separators=(',', ':')))
            return 0
        enabled = requested(os.environ)
        plan = json.loads(Path(args.plan).read_text()) if args.plan else None
        if enabled:
            preflight(args.root, os.environ, plan=plan)
        if args.command == 'preflight':
            require(enabled, 'SOURCE_MODE_NOT_REQUESTED')
        else:
            ordinary, private = matrices(plan, enabled)
            with open(os.environ['GITHUB_OUTPUT'], 'a') as f:
                f.write('matrix=' + json.dumps(ordinary, separators=(',', ':')) + '\n')
                f.write('private_matrix=' + json.dumps(private, separators=(',', ':')) + '\n')
                f.write('private_sources=' + str(enabled).lower() + '\n')
                require(re.fullmatch(r'[0-9a-f]{40}', plan['commit_sha']), 'SOURCE_COMMIT_INVALID')
                f.write('commit=' + plan['commit_sha'] + '\n')
        print(json.dumps({'source_mode': enabled, 'preflight': 'VERIFIED' if enabled else 'NOT_REQUESTED'}))
        return 0
    except Exception as error:
        # Never expose a private config, credential, raw subprocess output or path.
        reason = str(error) if type(error) is ValueError and re.fullmatch(r'SOURCE_[A-Z_]+', str(error)) else 'SOURCE_PREFLIGHT_ERROR'
        print(json.dumps({'preflight': 'BLOCKED', 'reason': reason}))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
