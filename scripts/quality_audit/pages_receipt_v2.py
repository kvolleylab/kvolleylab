"""Read-only diagnostic for trusted same-job inputs. Never grants audit approval."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

from . import sync_provenance_v2 as sync
from .prepare_sync_v2 import ALIASES, snapshots
from .roster_source_v2 import access_token, file_metadata, mapping_from_env, require


def verify_pair(root, commit, manifest, receipt):
    _, exports = snapshots(root, commit)
    doc = sync.strict_json(manifest)
    require(doc['commit'] == commit and doc['exports'] == exports, 'INPUT_EXPORTS')
    report = sync.strict_json(receipt)
    league = {x['path']: x['sha256'] for x in exports if x['source'] == 'league'}
    require(report.get('status') == 'DEPLOYED_VERIFIED'
            and report.get('expected_sha') == report.get('built_sha') == commit
            and type(report.get('build_requested')) is bool
            and isinstance(report.get('verified_files'), list)
            and sorted(report['verified_files']) == sorted(league)
            and report.get('verified_file_sha256') == league, 'RECEIPT_BINDING')
    payloads = {}
    for path in league:
        value = sync.strict_json(sync.git(root, 'show', commit + ':' + path))
        canonical = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)
        payloads[path] = sha256(canonical.encode()).hexdigest()
    require(report.get('verified_payload_sha256') == payloads, 'RECEIPT_PAYLOAD')
    verified = sync.timestamp(report['verified_at'])
    build = sync.github_build()
    require(build.get('commit') == commit and build.get('status') == 'built'
            and sync.timestamp(build['updated_at']) <= verified <= datetime.now(timezone.utc),
            'RECEIPT_BUILD')
    mapping = mapping_from_env('KVL_AUDIT_DRIVE_MAP', ALIASES)
    require(set(mapping) == set(ALIASES), 'SOURCE_BINDINGS_MISSING')
    token = access_token()
    require(token is not None, 'SOURCE_AUTH_MISSING')

    def revisions():
        return {key: file_metadata(mapping[key]['id'], token) for key in ALIASES}

    before = revisions()
    public = {path: sync.public_bytes(sync.ORIGIN + path) for path in sync.PATHS}
    result = sync.verify_sync(root, commit, manifest, build, before, public)
    require(before == revisions(), 'SOURCE_CHANGED_DURING_READ')
    require(build == sync.github_build(), 'BUILD_CHANGED_DURING_READ')
    require(sync.git(root, 'rev-parse', 'HEAD').decode().strip() == commit, 'BASE_SHA')
    return dict(result, receipt_sha256=sha256(receipt).hexdigest(), diagnostic_only=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--commit', required=True)
    parser.add_argument('--manifest', required=True, type=Path)
    parser.add_argument('--receipt', required=True, type=Path)
    args = parser.parse_args()
    try:
        result = verify_pair(Path.cwd(), args.commit, args.manifest.read_bytes(), args.receipt.read_bytes())
    except Exception:
        raise SystemExit('Deployment evidence could not be linked.') from None
    print(json.dumps(result, sort_keys=True))
