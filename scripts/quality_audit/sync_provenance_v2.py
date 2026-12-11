"""Compare source revisions, a public deployment manifest and GitHub Pages proof.

This consumer neither publishes a manifest nor changes a deployment workflow.
Git timestamps, data.updatedAt and HTTP Last-Modified are not deployment proof.
"""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
from urllib.error import HTTPError
from urllib.request import Request, build_opener

from .checks import SLUGS
from .core import check
from .roster_source_v2 import (ContractError, access_token, file_metadata,
                               mapping_from_env, require)
from .sources import NoRedirect, get_json

ORIGIN = 'https://kvolleylab.com/'
MANIFEST_URL = ORIGIN + '.well-known/kvl-deployment-v2.json'
BUILD_URL = 'https://api.github.com/repos/kvolleylab/kvolleylab/pages/builds/latest'
PATHS = tuple('data/competitions/' + slug + '/data.json' for slug in SLUGS)
MAX_BYTES = 4_000_000
REASONS = frozenset(('TIMESTAMP_FORMAT TIMESTAMP_VALUE PUBLIC_URL PUBLIC_RESPONSE PUBLIC_SIZE '
    'GITHUB_TOKEN MANIFEST_SIZE DUPLICATE_JSON_KEY CLOCK_TIMEZONE BASE_SHA MANIFEST_SCHEMA '
    'MANIFEST_IDENTITY DEPLOYED_BASE_MISMATCH DEPLOYED_TREE_MISMATCH PAGES_BUILD_PROOF '
    'DEPLOYMENT_TIME_ORDER SOURCE_COVERAGE SOURCE_PROVENANCE SOURCE_REVISION_CHANGED SOURCE_TIME_ORDER '
    'EXPORT_COVERAGE EXPORT_SOURCE_OR_DIGEST PUBLIC_EXPORT_TYPE EXPORT_CONTENT_MISMATCH '
    'LIVE_READ_NOT_REQUESTED SOURCE_BINDINGS_MISSING SOURCE_AUTH_MISSING BUILD_CHANGED_DURING_READ '
    'MANIFEST_CHANGED_DURING_READ SOURCE_CHANGED_DURING_READ PROVIDER_ACCESS_OR_SCHEMA '
    'SOURCE_MAPPING ACCESS_TOKEN SOURCE_METADATA').split())


def timestamp(value):
    require(isinstance(value, str) and bool(re.fullmatch(
        r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})', value)), 'TIMESTAMP_FORMAT')
    try:
        result = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError as exc:
        raise ContractError('TIMESTAMP_VALUE') from exc
    return result.astimezone(timezone.utc)


def public_bytes(url):
    require(url in {MANIFEST_URL, *(ORIGIN + path for path in PATHS)}, 'PUBLIC_URL')
    request = Request(url, method='GET', headers={'User-Agent': 'KVL-Quality-Audit/2',
                                                'Cache-Control': 'no-cache'})
    with build_opener(NoRedirect).open(request, timeout=20) as response:
        require(response.status == 200 and response.geturl() == url, 'PUBLIC_RESPONSE')
        body = response.read(MAX_BYTES + 1)
    require(len(body) <= MAX_BYTES, 'PUBLIC_SIZE')
    return body


def github_build():
    token = os.environ.get('GITHUB_TOKEN')
    if token is not None:
        require(isinstance(token, str) and 0 < len(token) <= 8192
                and all(33 <= ord(c) <= 126 for c in token), 'GITHUB_TOKEN')
    # Credentials are sent only to this exact GitHub API route, never the site.
    return get_json(BUILD_URL, token=token)


def git(root, *args):
    return subprocess.run(['git', *args], cwd=root, check=True, capture_output=True,
                          timeout=20).stdout


def strict_json(raw):
    require(isinstance(raw, bytes) and len(raw) <= MAX_BYTES, 'MANIFEST_SIZE')
    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, 'DUPLICATE_JSON_KEY')
            result[key] = value
        return result
    return json.loads(raw, object_pairs_hook=unique)


def verify_sync(root, base_sha, raw_manifest, build, source_meta, public, *, now=None):
    """All proof comes from independently read providers; no user PASS flags."""
    root = Path(root)
    now = now or datetime.now(timezone.utc)
    require(now.tzinfo is not None, 'CLOCK_TIMEZONE')
    require(isinstance(base_sha, str) and re.fullmatch(r'[a-f0-9]{40}', base_sha), 'BASE_SHA')
    manifest = strict_json(raw_manifest)
    require(isinstance(manifest, dict) and set(manifest) == {
        'schema', 'repository', 'commit', 'tree', 'generated_at', 'sources', 'exports'}, 'MANIFEST_SCHEMA')
    require(manifest['schema'] == 'KVL_DEPLOYMENT_V2' and manifest['repository'] == 'kvolleylab/kvolleylab', 'MANIFEST_IDENTITY')
    require(manifest['commit'] == base_sha, 'DEPLOYED_BASE_MISMATCH')
    tree = git(root, 'rev-parse', base_sha + '^{tree}').decode().strip()
    require(manifest['tree'] == tree, 'DEPLOYED_TREE_MISMATCH')
    build_match = re.fullmatch(r'https://api\.github\.com/repos/kvolleylab/kvolleylab/pages/builds/([1-9][0-9]{0,14})',
                              str(build.get('url', '')) if isinstance(build, dict) else '')
    require(isinstance(build, dict) and build_match
            and ('id' not in build or (type(build['id']) is int and build['id'] == int(build_match[1])))
            and build.get('status') == 'built' and build.get('commit') == base_sha
            and isinstance(build.get('error'), dict) and build['error'].get('message') is None, 'PAGES_BUILD_PROOF')
    generated, started, finished = map(timestamp, (manifest['generated_at'], build.get('created_at'), build.get('updated_at')))
    require(generated <= started <= finished <= now + timedelta(seconds=60), 'DEPLOYMENT_TIME_ORDER')
    sources = manifest['sources']
    require(isinstance(sources, dict) and set(sources) == {'cup', 'league'}
            and set(source_meta) == set(sources), 'SOURCE_COVERAGE')
    for alias, item in sources.items():
        require(isinstance(item, dict) and set(item) == {'version', 'modified_at', 'observed_at'}
                and isinstance(item['version'], str) and item['version'].isdigit(), 'SOURCE_PROVENANCE')
        actual = source_meta[alias]
        require(item['version'] == actual.get('version')
                and timestamp(item['modified_at']) == timestamp(actual.get('modifiedTime')), 'SOURCE_REVISION_CHANGED')
        require(timestamp(item['modified_at']) <= timestamp(item['observed_at']) <= generated, 'SOURCE_TIME_ORDER')
    exports = manifest['exports']
    require(isinstance(exports, list) and len(exports) == len(PATHS)
            and all(isinstance(x, dict) and set(x) == {'path', 'source', 'sha256'} for x in exports)
            and {x['path'] for x in exports} == set(PATHS)
            and len({x['path'] for x in exports}) == len(exports)
            and set(public) == set(PATHS), 'EXPORT_COVERAGE')
    for item in exports:
        path = item['path']
        require(item['source'] == ('cup' if '/kovo-cup-' in path else 'league')
                and isinstance(item['sha256'], str) and re.fullmatch(r'[a-f0-9]{64}', item['sha256']), 'EXPORT_SOURCE_OR_DIGEST')
        proposed = (root / path).read_bytes()
        deployed = git(root, 'show', base_sha + ':' + path)
        require(isinstance(public[path], bytes) and len(public[path]) <= MAX_BYTES, 'PUBLIC_EXPORT_TYPE')
        require(all(sha256(raw).hexdigest() == item['sha256'] for raw in (proposed, deployed, public[path])), 'EXPORT_CONTENT_MISMATCH')
    return dict(manifest_sha256=sha256(raw_manifest).hexdigest(), published_commit=base_sha,
                published_tree=tree, pages_build_id=int(build_match[1]), pages_created_at=build['created_at'],
                pages_completed_at=build['updated_at'], source_count=len(sources), export_count=len(exports))


def sync_timestamp_check(root, base_sha, *, live=False):
    evidence = {'contract': 'KVL_DEPLOYMENT_V2', 'manifest_url': MANIFEST_URL}
    outcome = 'NOT VERIFIED'
    try:
        require(live, 'LIVE_READ_NOT_REQUESTED')
        raw = public_bytes(MANIFEST_URL)
        # Parse before touching authenticated sources. A HTML 200 is not proof.
        strict_json(raw)
        mapping = mapping_from_env('KVL_AUDIT_DRIVE_MAP', ('cup', 'league'))
        require(set(mapping) == {'cup', 'league'}, 'SOURCE_BINDINGS_MISSING')
        token = access_token()
        require(token is not None, 'SOURCE_AUTH_MISSING')
        build = github_build()
        source_meta = {name: file_metadata(entry['id'], token) for name, entry in mapping.items()}
        public = {path: public_bytes(ORIGIN + path) for path in PATHS}
        evidence.update(verify_sync(root, base_sha, raw, build, source_meta, public))
        require(build == github_build(), 'BUILD_CHANGED_DURING_READ')
        require(raw == public_bytes(MANIFEST_URL), 'MANIFEST_CHANGED_DURING_READ')
        for name, entry in mapping.items():
            require(source_meta[name] == file_metadata(entry['id'], token), 'SOURCE_CHANGED_DURING_READ')
        outcome = 'PASS'
    except HTTPError as error:
        evidence['reason'] = 'PROVIDER_HTTP_' + str(error.code)
    except Exception as error:
        evidence['reason'] = str(error) if isinstance(error, ContractError) else 'PROVIDER_ACCESS_OR_SCHEMA'
    row = check('sync:timestamps', outcome, count=evidence.get('export_count', 0),
                note='원장 revision·배포 manifest·GitHub Pages 완료 기록·운영 4개 JSON 해시를 독립 대조. 증거 부재/불일치는 미검증.',
                operational=outcome != 'PASS')
    row['evidence'] = evidence
    return row


def public_evidence(value):
    safe = {'contract': 'KVL_DEPLOYMENT_V2', 'manifest_url': MANIFEST_URL}
    reason = value.get('reason')
    if isinstance(reason, str) and (reason in REASONS or re.fullmatch(r'PROVIDER_HTTP_[1-5][0-9]{2}', reason)):
        safe['reason'] = reason
    for key, length in [('manifest_sha256', 64), ('published_commit', 40), ('published_tree', 40)]:
        if isinstance(value.get(key), str) and re.fullmatch('[a-f0-9]{' + str(length) + '}', value[key]):
            safe[key] = value[key]
    for key in ('pages_build_id', 'source_count', 'export_count'):
        if type(value.get(key)) is int and 0 <= value[key] <= 10**15:
            safe[key] = value[key]
    for key in ('pages_created_at', 'pages_completed_at'):
        try:
            safe[key] = timestamp(value[key]).isoformat()
        except (KeyError, ValueError, TypeError):
            pass
    return safe
