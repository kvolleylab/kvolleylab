"""Read-only GitHub provenance + sealed-report consumer. Never merges or deploys.

Run this module from an independently trusted checkout. The policy must come from
an approved controller, never from the candidate PR, artifact or run being checked.
A saved HTTP transcript is a replay fixture, not authenticated GitHub evidence.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import threading
from urllib.error import HTTPError
from urllib.parse import urlparse
from urllib.request import Request, build_opener, HTTPRedirectHandler
import zipfile

from . import release_gate_v2 as report_gate
from .pipeline_v2 import aggregate, canonical, digest, identity, load_bundles

MAX_JSON = 8_000_000
MAX_ZIP = 32_000_000
MAX_PAGES = 6
MAX_COLLECTION_ITEMS = 512
MAX_METADATA_BYTES = 16_000_000
MAX_STAGES = 128
MAX_REQUIRED_ARTIFACTS = MAX_STAGES + 2
MAX_TOTAL_ZIP_BYTES = 16_000_000
MAX_TOTAL_UNCOMPRESSED_BYTES = 32_000_000
MAX_SOURCE_OBJECT_BYTES = 16_000_000
MAX_TOTAL_SOURCE_BYTES = 64_000_000
FILES = (*report_gate.REQUIRED_FILES, 'report-seal.json', 'release-gate.json')
WORKFLOW_PATH = '.github/workflows/kvl-quality-audit-v1.yml'
SHA = re.compile(r'[0-9a-f]{40}')
HEX = re.compile(r'[0-9a-f]{64}')
REPO = re.compile(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+')


class Rejected(ValueError):
    pass


class EvidenceBudget:
    """One budget shared by final, plan and every stage, including extraction."""
    def __init__(self):
        self.artifacts = self.compressed = self.uncompressed = 0

    def reserve_archive(self, size):
        require(type(size) is int and size > 0, 'ARTIFACT_SIZE_INVALID')
        require(self.artifacts + 1 <= MAX_REQUIRED_ARTIFACTS, 'ARTIFACT_COUNT_LIMIT')
        require(self.compressed + size <= MAX_TOTAL_ZIP_BYTES, 'ARTIFACT_TOTAL_SIZE_LIMIT')
        self.artifacts += 1
        self.compressed += size

    def reserve_members(self, members):
        size = sum(member.file_size for member in members)
        require(self.uncompressed + size <= MAX_TOTAL_UNCOMPRESSED_BYTES, 'ARTIFACT_EXPANSION_LIMIT')
        self.uncompressed += size


def require(value, code):
    if not value:
        raise Rejected(code)


def integer(value):
    return type(value) is int and value > 0


def exact(left, right):
    return canonical(left) == canonical(right)


def stamp(value):
    require(isinstance(value, str), 'TIMESTAMP_INVALID')
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    require(parsed.tzinfo is not None, 'TIMESTAMP_INVALID')
    return parsed


def validate_policy(policy):
    require(isinstance(policy, dict) and type(policy.get('schema_version')) is int and policy['schema_version'] == 1,
            'POLICY_INVALID')
    expected = policy['identity']
    report_gate.validate_expected(expected)
    require(expected['live'] is True, 'LIVE_AUDIT_REQUIRED')
    require(REPO.fullmatch(policy['repository']['full_name']) and
            integer(policy['repository']['id']), 'POLICY_INVALID')
    require(integer(policy['workflow']['id']) and policy['workflow']['path'] == WORKFLOW_PATH and
            HEX.fullmatch(policy['workflow']['sha256']), 'POLICY_INVALID')
    run = policy['run']
    require(integer(run['id']) and integer(run['attempt']) and
            str(run['id']) == expected['run_id'] and run['event'] in ('pull_request', 'workflow_dispatch') and
            isinstance(run['head_branch'], str) and bool(run['head_branch']), 'POLICY_INVALID')
    for actor in ('actor', 'triggering_actor'):
        require(integer(run[actor]['id']) and isinstance(run[actor]['login'], str) and
                bool(run[actor]['login']), 'POLICY_INVALID')
    if run['event'] == 'workflow_dispatch':
        # Supplied only by the independently trusted controller, never by a
        # candidate report. The approved workflow itself enforces this pin.
        approval = policy.get('source_approval')
        require(exact(approval, dict(reviewed_sha=expected['head_sha'],
                                     owner=run['actor'], private_sources=True)) and
                exact(run['actor'], run['triggering_actor']) and
                run['actor']['login'] == policy['repository']['full_name'].split('/')[0],
                'MANUAL_SOURCE_APPROVAL_REQUIRED')
    else:
        require('source_approval' not in policy, 'SOURCE_APPROVAL_EVENT_MISMATCH')
    require(integer(policy['pull_request_number']) and integer(policy['artifact_id']) and
            integer(policy['check_app_id']) and policy['base_ref'] == 'main', 'POLICY_INVALID')
    optional = policy['optional_jobs']
    require(isinstance(optional, list) and all(isinstance(n, str) and n for n in optional) and
            len(optional) == len(set(optional)), 'POLICY_INVALID')
    return expected


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class GitHubGET:
    """Bounded GET-only client. Bearer credentials never follow artifact redirects."""
    authoritative = True

    def __init__(self, token=None, opener=None):
        self.token = token
        self.opener = opener or build_opener(NoRedirect())
        self.metadata_bytes = 0

    def _get(self, url, maximum, authenticated=False):
        headers = {'Accept': 'application/vnd.github+json', 'Accept-Encoding': 'identity',
                   'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'KVL-readonly-release-provenance-v2'}
        if authenticated and self.token:
            headers['Authorization'] = 'Bearer ' + self.token
        response = self.opener.open(Request(url, headers=headers, method='GET'), timeout=20)
        with response:
            require(response.status == 200, 'HTTP_READ_FAILED')
            require(response.headers.get('Content-Encoding', 'identity') == 'identity', 'HTTP_ENCODING_INVALID')
            value = response.read(maximum + 1)
            require(len(value) <= maximum, 'HTTP_BODY_TOO_LARGE')
            return value

    def json(self, path):
        require(isinstance(path, str) and path.startswith('/repos/') and
                not any(s in path for s in ('://', '#', '\\', '..')), 'HTTP_PATH_INVALID')
        remaining = MAX_METADATA_BYTES - self.metadata_bytes
        require(remaining > 0, 'METADATA_TOTAL_SIZE_LIMIT')
        data = self._get('https://api.github.com' + path, min(MAX_JSON, remaining), True)
        self.metadata_bytes += len(data)
        return json.loads(data)

    def archive(self, repository, artifact_id):
        require(REPO.fullmatch(repository) and integer(artifact_id), 'HTTP_PATH_INVALID')
        url = f'https://api.github.com/repos/{repository}/actions/artifacts/{artifact_id}/zip'
        try:
            return self._get(url, MAX_ZIP, True)
        except HTTPError as exc:
            require(exc.code == 302, 'ARTIFACT_DOWNLOAD_FAILED')
            target = exc.headers.get('Location', '')
            parsed = urlparse(target)
            host = parsed.hostname or ''
            require(parsed.scheme == 'https' and parsed.port in (None, 443) and
                    not parsed.username and not parsed.password and not parsed.fragment and
                    (re.fullmatch(r'[a-z0-9-]+\.blob\.core\.windows\.net', host) or
                     re.fullmatch(r'[a-z0-9.-]+\.actions\.githubusercontent\.com', host)),
                    'ARTIFACT_REDIRECT_REJECTED')
            # Separate request has no Authorization, even for a permitted host.
            return self._get(target, MAX_ZIP, False)


class SnapshotGET:
    """Explicit replay adapter; cannot provide authoritative provenance."""
    authoritative = False

    def __init__(self, snapshot, archive):
        self.responses = json.loads(Path(snapshot).read_text())['responses']
        self.archive_path = Path(archive)

    def json(self, path):
        return self.responses[path]

    def archive(self, repository, artifact_id):
        require(integer(artifact_id), 'ARTIFACT_METADATA_INVALID')
        path = self.archive_path / f'{artifact_id}.zip' if self.archive_path.is_dir() else self.archive_path
        require(0 < path.stat().st_size <= MAX_ZIP, 'ARTIFACT_SIZE_INVALID')
        return path.read_bytes()


def collection(client, path, field):
    rows, total = [], None
    for page in range(1, MAX_PAGES + 1):
        body = client.json(f'{path}?per_page=100&page={page}')
        require(isinstance(body, dict) and type(body.get('total_count')) is int and
                0 <= body['total_count'] <= MAX_COLLECTION_ITEMS and isinstance(body.get(field), list),
                'COLLECTION_INVALID')
        if total is None:
            total = body['total_count']
        require(total == body['total_count'] and len(body[field]) <= 100, 'COLLECTION_CHANGED')
        rows.extend(body[field])
        require(len(rows) <= total, 'COLLECTION_DUPLICATE_OR_OVERSIZED')
        if len(rows) == total:
            require(all(isinstance(r, dict) and integer(r.get('id')) for r in rows) and
                    len({r['id'] for r in rows}) == len(rows), 'COLLECTION_DUPLICATE_OR_INVALID')
            return rows
        require(len(body[field]) == 100, 'COLLECTION_INCOMPLETE')
    raise Rejected('COLLECTION_TOO_LARGE')


def implementation_path(path):
    parts = path.split('/')
    return ((len(parts) == 3 and parts[:2] == ['scripts', 'quality_audit'] and
             Path(path).suffix in ('.py', '.cjs', '.mjs', '.json')) or
            (len(parts) == 3 and parts[:2] == ['config', 'quality-audit'] and Path(path).suffix == '.json') or
            (len(parts) == 2 and parts[0] == 'tests' and Path(path).suffix in ('.py', '.cjs', '.mjs')) or
            path.startswith('tests/fixtures/') or
            (len(parts) == 2 and parts[0] == 'scripts' and path.endswith('.py')) or
            path in ('scripts/quality_audit/requirements.txt', WORKFLOW_PATH))


class GitObjects:
    """Read immutable local Git objects, never execute candidate code or read working files."""
    def __init__(self, root):
        self.root = Path(root)

    def _git(self, *args):
        # A post-communicate size check would already have allocated an unbounded
        # blob. Read at most the bound plus one byte and kill a stalled/oversized git.
        with subprocess.Popen(['git', '--no-replace-objects', *args], cwd=self.root,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as process:
            timer = threading.Timer(30, process.kill)
            timer.daemon = True
            timer.start()
            try:
                data = process.stdout.read(MAX_SOURCE_OBJECT_BYTES + 1)
                if len(data) > MAX_SOURCE_OBJECT_BYTES:
                    process.kill()
                    raise Rejected('SOURCE_TOO_LARGE')
                require(process.wait() == 0, 'SOURCE_READ_FAILED')
                return data
            finally:
                timer.cancel()

    def verify(self, policy):
        expected = policy['identity']
        sha = expected['commit_sha']
        require(self._git('rev-parse', sha + '^{tree}').decode().strip() == expected['tree_sha'],
                'SOURCE_TREE_MISMATCH')
        entries = self._git('ls-tree', '-r', '-z', sha).split(b'\0')
        hashes, workflow, source_bytes = [], None, 0
        for entry in entries:
            if not entry:
                continue
            meta, raw_path = entry.split(b'\t', 1)
            path = raw_path.decode('utf-8')
            if not implementation_path(path):
                continue
            mode, kind, object_sha = meta.decode().split()
            require(kind == 'blob' and mode in ('100644', '100755'), 'SOURCE_FILE_TYPE_INVALID')
            data = self._git('cat-file', 'blob', object_sha)
            source_bytes += len(data)
            require(source_bytes <= MAX_TOTAL_SOURCE_BYTES, 'SOURCE_TOTAL_SIZE_LIMIT')
            sha256 = hashlib.sha256(data).hexdigest()
            hashes.append((path, sha256))
            if path == WORKFLOW_PATH:
                workflow = sha256
        require(workflow == policy['workflow']['sha256'], 'UNTRUSTED_WORKFLOW_SOURCE')
        require(digest(sorted(hashes)) == expected['implementation_digest'], 'UNTRUSTED_AUDIT_IMPLEMENTATION')


def check_repo(value, expected):
    require(isinstance(value, dict) and integer(value.get('id')) and value['id'] == expected['id'] and
            value.get('full_name') == expected['full_name'], 'REPOSITORY_MISMATCH')


def check_run(run, policy):
    expected = policy['run']
    require(integer(run.get('id')) and run['id'] == expected['id'] and
            integer(run.get('run_attempt')) and run['run_attempt'] == expected['attempt'] and
            integer(run.get('workflow_id')) and run['workflow_id'] == policy['workflow']['id'] and
            run.get('path') == policy['workflow']['path'], 'RUN_WORKFLOW_MISMATCH')
    check_repo(run.get('repository'), policy['repository'])
    check_repo(run.get('head_repository'), policy['repository'])
    require(run.get('event') == expected['event'] and run.get('head_branch') == expected['head_branch'] and
            run.get('head_sha') == policy['identity']['head_sha'], 'RUN_TARGET_MISMATCH')
    require(run.get('status') == 'completed' and run.get('conclusion') == 'success', 'RUN_NOT_SUCCESS')
    for actor in ('actor', 'triggering_actor'):
        actual = run.get(actor, {})
        require(integer(actual.get('id')) and actual['id'] == expected[actor]['id'] and
                actual.get('login') == expected[actor]['login'], 'RUN_ACTOR_MISMATCH')
    prs = run.get('pull_requests')
    if expected['event'] == 'workflow_dispatch':
        # Manual runs have no PR association. check_pr and the two-parent merge
        # object below independently bind the open PR, head, base and merge tree.
        require(prs == [], 'MANUAL_RUN_PULL_REQUEST_MISMATCH')
    else:
        require(isinstance(prs, list) and len(prs) == 1 and
                prs[0].get('number') == policy['pull_request_number'], 'RUN_PULL_REQUEST_MISMATCH')
    for key, sha, ref in ([] if expected['event'] == 'workflow_dispatch' else [('head', policy['identity']['head_sha'], expected['head_branch']),
                          ('base', policy['identity']['base_sha'], policy['base_ref'])]):
        row = prs[0].get(key, {})
        require(row.get('sha') == sha and row.get('ref') == ref and
                integer(row.get('repo', {}).get('id')) and
                row['repo']['id'] == policy['repository']['id'], 'RUN_PULL_REQUEST_IDENTITY_MISMATCH')
    require(run.get('referenced_workflows') == [], 'UNTRUSTED_REUSABLE_WORKFLOW')
    require(integer(run.get('check_suite_id')), 'RUN_CHECK_SUITE_MISSING')


def check_pr(pr, policy):
    identity = policy['identity']
    require(pr.get('number') == policy['pull_request_number'] and pr.get('state') == 'open' and
            pr.get('merged') is False and pr.get('merge_commit_sha') == identity['commit_sha'],
            'PULL_REQUEST_CANDIDATE_MISMATCH')
    for key, sha in [('head', identity['head_sha']), ('base', identity['base_sha'])]:
        row = pr.get(key, {})
        check_repo(row.get('repo'), policy['repository'])
        require(row.get('sha') == sha, 'PULL_REQUEST_IDENTITY_MISMATCH')
    require(pr['base'].get('ref') == policy['base_ref'] and
            pr['head'].get('ref') == policy['run']['head_branch'], 'PULL_REQUEST_REF_MISMATCH')


def check_base(value, policy):
    require(value.get('ref') == 'refs/heads/' + policy['base_ref'] and
            value.get('object', {}).get('type') == 'commit' and
            value['object'].get('sha') == policy['identity']['base_sha'], 'BASE_MOVED')


def artifact_metadata(artifact, policy, now):
    run = artifact.get('workflow_run', {})
    require(run.get('id') == policy['run']['id'] and
            run.get('head_sha') == policy['identity']['head_sha'] and
            run.get('repository_id') == policy['repository']['id'] and
            run.get('head_repository_id') == policy['repository']['id'], 'ARTIFACT_RUN_MISMATCH')
    require(artifact.get('expired') is False and stamp(artifact.get('expires_at')) > now,
            'ARTIFACT_EXPIRED')
    require(type(artifact.get('size_in_bytes')) is int and
            0 < artifact['size_in_bytes'] <= MAX_ZIP and
            isinstance(artifact.get('digest'), str) and
            re.fullmatch(r'sha256:[0-9a-f]{64}', artifact['digest']), 'ARTIFACT_METADATA_INVALID')


def unpack_artifact(data, artifact, output, filenames, budget=None):
    if budget is None:
        budget = EvidenceBudget()
        budget.reserve_archive(artifact['size_in_bytes'])
    require(isinstance(data, bytes) and len(data) == artifact['size_in_bytes'] and
            len(data) <= MAX_ZIP, 'ARTIFACT_SIZE_MISMATCH')
    require('sha256:' + hashlib.sha256(data).hexdigest() == artifact['digest'], 'ARTIFACT_DIGEST_MISMATCH')
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        members = archive.infolist()
        require(Counter(m.filename for m in members) == Counter(filenames), 'ZIP_FILE_SET_INVALID')
        # Reserve the entire central-directory expansion before extracting any member.
        budget.reserve_members(members)
        for member in members:
            mode = member.external_attr >> 16
            require(not member.flag_bits & 1 and not stat.S_ISLNK(mode) and
                    (stat.S_IFMT(mode) in (0, stat.S_IFREG)) and
                    0 < member.file_size <= report_gate.MAX_ARTIFACT_BYTES and
                    member.file_size <= max(member.compress_size, 1) * 200, 'ZIP_MEMBER_INVALID')
            value = archive.read(member)
            require(len(value) == member.file_size, 'ZIP_MEMBER_INVALID')
            (Path(output) / member.filename).write_bytes(value)


def unpack_report(data, artifact, output):
    unpack_artifact(data, artifact, output, FILES)


def download_unpack(client, policy, artifact, output, filenames, budget):
    # Check declared cumulative download cost before requesting the next body.
    budget.reserve_archive(artifact['size_in_bytes'])
    unpack_artifact(client.archive(policy['repository']['full_name'], artifact['id']),
                    artifact, output, filenames, budget)


def verify_independent_artifacts(client, policy, artifacts, report, budget):
    """Reconsume each required ZIP, including its checkpoint and seal, without rerunning tests."""
    run_id, attempt = policy['run']['id'], policy['run']['attempt']
    by_name = {a['name']: a for a in artifacts}
    with tempfile.TemporaryDirectory(prefix='kvl-provenance-stages-') as temporary:
        root = Path(temporary)
        artifact = by_name[f'kvl-audit-plan-{run_id}-{attempt}']
        download_unpack(client, policy, artifact, root, ('plan.json',), budget)
        plan = json.loads((root / 'plan.json').read_text())
        require(exact(identity(plan), policy['identity']) and exact(plan['stages'], report['manifest']),
                'PLAN_ARTIFACT_MISMATCH')
        stage_root = root / 'stages'
        stage_root.mkdir()
        for stage in plan['stages']:
            folder = stage_root / stage['id']
            folder.mkdir()
            artifact = by_name[f'kvl-audit-stage-{run_id}-{attempt}-{stage["id"]}']
            download_unpack(client, policy, artifact, folder,
                            ('result.json', 'checkpoint.json', 'seal.json'), budget)
        verified = aggregate(plan, load_bundles(stage_root), policy['identity']['base_sha'],
                             {'plan': 'success', 'checks': 'success'})
        require(verified['outcome'] == 'PASS', 'STAGE_EVIDENCE_NOT_PASS')
        atomic_ids = {cid for stage in plan['stages'] for cid in stage['check_ids']}
        atomic = {c['id']: {k: v for k, v in c.items() if k not in {'findings', 'covered_entities'}}
                  for c in verified['checks'] if c['id'] in atomic_ids}
        reported = {c['id']: c for c in report['checks'] if c['id'] in atomic_ids}
        require(exact(atomic, reported), 'REPORT_STAGE_RESULT_MISMATCH')
        require(exact(sorted(verified['stages'], key=lambda s: s['stage_id']),
                      sorted(report['stages'], key=lambda s: s['stage_id'])), 'REPORT_STAGE_SUMMARY_MISMATCH')


def _verify(client, policy, source, now):
    expected = validate_policy(policy)
    repository = policy['repository']['full_name']
    prefix = '/repos/' + repository
    run_id, attempt = policy['run']['id'], policy['run']['attempt']
    run_path = f'{prefix}/actions/runs/{run_id}'
    pr_path = f'{prefix}/pulls/{policy["pull_request_number"]}'
    base_path = f'{prefix}/git/ref/heads/{policy["base_ref"]}'
    run = client.json(run_path)
    check_run(run, policy)
    workflow = client.json(f'{prefix}/actions/workflows/{policy["workflow"]["id"]}')
    require(workflow.get('id') == policy['workflow']['id'] and workflow.get('path') == WORKFLOW_PATH and
            workflow.get('state') == 'active', 'WORKFLOW_REGISTRATION_MISMATCH')
    check_pr(client.json(pr_path), policy)
    check_base(client.json(base_path), policy)
    commit = client.json(f'{prefix}/git/commits/{expected["commit_sha"]}')
    require(commit.get('sha') == expected['commit_sha'] and
            commit.get('tree', {}).get('sha') == expected['tree_sha'] and
            [p.get('sha') for p in commit.get('parents', [])] == [expected['base_sha'], expected['head_sha']],
            'MERGE_COMMIT_MISMATCH')
    if policy['run']['event'] == 'workflow_dispatch':
        head = client.json(f'{prefix}/git/commits/{expected["head_sha"]}')
        require(head.get('sha') == expected['head_sha'] and
                head.get('tree', {}).get('sha') == expected['tree_sha'], 'MANUAL_UNREVIEWED_MERGE_TREE')
    # GitHub's authenticated tree identity and local immutable object hashes bind
    # the approved source digest without importing/executing candidate Python.
    source.verify(policy)
    jobs = collection(client, f'{run_path}/attempts/{attempt}/jobs', 'jobs')
    artifacts = collection(client, f'{run_path}/artifacts', 'artifacts')
    name = f'kvl-quality-audit-{run_id}-{attempt}'
    selected = [a for a in artifacts if a.get('name') == name]
    require(len(selected) == 1 and selected[0]['id'] == policy['artifact_id'], 'FINAL_ARTIFACT_MISSING_OR_DUPLICATE')
    artifact = selected[0]
    artifact_metadata(artifact, policy, now)
    budget = EvidenceBudget()
    with tempfile.TemporaryDirectory(prefix='kvl-provenance-') as temporary:
        download_unpack(client, policy, artifact, temporary, FILES, budget)
        result = report_gate.verify_report_directory(temporary, expected)
        require(result['outcome'] == 'PASS', 'REPORT_' + result.get('blockers', ['REJECTED'])[0]
                if result['outcome'] != 'PASS' else 'REPORT_REJECTED')
        report = json.loads((Path(temporary) / 'report.json').read_text())
        stages = report['manifest']
        require(len(stages) <= MAX_STAGES, 'STAGE_COUNT_LIMIT')
    required_names = ['plan', 'KVL Quality Audit / Final gate'] + ['Audit / ' + s['id'] for s in stages]
    allowed_names = required_names + policy['optional_jobs']
    require(len(set(allowed_names)) == len(allowed_names) and
            Counter(j.get('name') for j in jobs) == Counter(allowed_names), 'JOB_SET_MISMATCH')
    for job in jobs:
        require(job.get('run_id') == run_id and job.get('run_attempt') == attempt and
                job.get('head_sha') == expected['head_sha'] and job.get('status') == 'completed', 'JOB_IDENTITY_OR_STATUS_INVALID')
        allowed_conclusions = ('success', 'skipped') if job['name'] in policy['optional_jobs'] else ('success',)
        require(job.get('conclusion') in allowed_conclusions, 'JOB_NOT_SUCCESS')
        check_url = job.get('check_run_url', '')
        match = re.fullmatch(r'https://api\.github\.com' + re.escape(prefix) + r'/check-runs/([0-9]+)', check_url)
        require(match is not None, 'CHECK_RUN_URL_INVALID')
        check = client.json(prefix + '/check-runs/' + match.group(1))
        require(check.get('id') == int(match.group(1)) and check.get('name') == job['name'] and
                check.get('head_sha') == expected['head_sha'] and check.get('status') == 'completed' and
                check.get('conclusion') == job['conclusion'] and
                check.get('app', {}).get('id') == policy['check_app_id'] and
                check.get('check_suite', {}).get('id') == run['check_suite_id'] and
                check.get('details_url') == f'https://github.com/{repository}/actions/runs/{run_id}/job/{job["id"]}',
                'CHECK_RUN_PROVENANCE_MISMATCH')
    required_artifacts = [name, f'kvl-audit-plan-{run_id}-{attempt}'] + [
        f'kvl-audit-stage-{run_id}-{attempt}-{s["id"]}' for s in stages]
    require(len(required_artifacts) <= MAX_REQUIRED_ARTIFACTS, 'ARTIFACT_COUNT_LIMIT')
    total_zip = 0
    for artifact_name in required_artifacts:
        found = [a for a in artifacts if a.get('name') == artifact_name]
        require(len(found) == 1, 'REQUIRED_ARTIFACT_MISSING_OR_DUPLICATE')
        artifact_metadata(found[0], policy, now)
        total_zip += found[0]['size_in_bytes']
    require(total_zip <= MAX_TOTAL_ZIP_BYTES, 'ARTIFACT_TOTAL_SIZE_LIMIT')
    verify_independent_artifacts(client, policy, artifacts, report, budget)
    # Late reads detect movement during download/validation. The eventual writer
    # still needs compare-and-swap; this read-only check cannot make a lock.
    current_run = client.json(run_path)
    check_run(current_run, policy)
    require(current_run['check_suite_id'] == run['check_suite_id'], 'RUN_CHANGED')
    check_pr(client.json(pr_path), policy)
    check_base(client.json(base_path), policy)
    return dict(outcome='PASS', blockers=[], check_count=result['check_count'],
                job_count=len(jobs), artifact_count=len(required_artifacts), release_authorized=False)


def verify(client, policy, source, now=None):
    """Fixed-code output only; a replay can validate a contract but cannot authorize release."""
    try:
        result = _verify(client, policy, source, now or datetime.now(timezone.utc))
    except (Rejected, report_gate.Rejected) as exc:
        result = {'outcome': 'BLOCKED', 'blockers': [str(exc)], 'release_authorized': False}
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError,
            subprocess.SubprocessError, zipfile.BadZipFile, RuntimeError):
        result = {'outcome': 'BLOCKED', 'blockers': ['PROVENANCE_MALFORMED_OR_UNAVAILABLE'], 'release_authorized': False}
    if not client.authoritative:
        return dict(outcome='BLOCKED', blockers=['OFFLINE_REPLAY_NOT_AUTHORITATIVE'],
                    replay_outcome=result['outcome'], replay_blockers=result['blockers'], release_authorized=False)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description='Read-only GitHub provenance and full report validation; never deploys.')
    parser.add_argument('--policy', required=True)
    parser.add_argument('--source-repo', required=True)
    parser.add_argument('--metadata-snapshot')
    parser.add_argument('--archive')
    args = parser.parse_args(argv)
    try:
        require(bool(args.metadata_snapshot) == bool(args.archive), 'REPLAY_ARGUMENTS_INVALID')
        policy = json.loads(Path(args.policy).read_text())
        client = SnapshotGET(args.metadata_snapshot, args.archive) if args.metadata_snapshot else GitHubGET(os.getenv('GH_TOKEN'))
        result = verify(client, policy, GitObjects(args.source_repo))
    except (OSError, ValueError, KeyError, TypeError):
        result = {'outcome': 'BLOCKED', 'blockers': ['POLICY_OR_REPLAY_UNREADABLE'], 'release_authorized': False}
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result['outcome'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
