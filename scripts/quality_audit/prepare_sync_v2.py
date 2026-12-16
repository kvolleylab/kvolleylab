"""Read-only pre-build manifest generator. No upload, deploy, or audit status change."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re

from . import checks, sources
from .roster_source_v2 import access_token, file_metadata, mapping_from_env, require
from .sync_provenance_v2 import PATHS, git, strict_json, timestamp

ALIASES = ('cup', 'league')


def now():
    return datetime.now(timezone.utc).isoformat()


def snapshots(root, commit):
    require(re.fullmatch(r'[0-9a-f]{40}', commit) and
            git(root, 'rev-parse', 'HEAD').decode().strip() == commit, 'BASE_SHA')
    groups = {key: [] for key in ALIASES}
    exports = []
    for path in PATHS:
        alias = 'cup' if '/kovo-cup-' in path else 'league'
        config_path = path.removesuffix('data.json') + 'config.json'
        config = strict_json(git(root, 'show', commit + ':' + config_path))
        require(config['slug'] == path.split('/')[2], 'EXPORT_PATH')
        raw = git(root, 'show', commit + ':' + path)
        require((Path(root) / path).read_bytes() == raw, 'EXPORT_WORKTREE_MISMATCH')
        data = strict_json(raw)
        rows = checks.normalized_local(config, data)
        require(len(rows) == (12 if alias == 'cup' else 126), 'EXPORT_COUNT')
        require(checks.matches(config, data, path)['outcome'] == 'PASS', 'EXPORT_INVALID')
        groups[alias].extend(rows)
        exports.append(dict(path=path, source=alias, sha256=sha256(raw).hexdigest()))
    return groups, exports


def prepare(root, commit):
    groups, exports = snapshots(root, commit)
    mapping = mapping_from_env('KVL_AUDIT_DRIVE_MAP', ALIASES)
    require(set(mapping) == set(ALIASES), 'SOURCE_BINDINGS_MISSING')
    token = access_token()
    require(token is not None, 'SOURCE_AUTH_MISSING')

    def revisions():
        return {k: file_metadata(mapping[k]['id'], token) for k in ALIASES}

    before = revisions()
    records = {}
    for alias, rows in groups.items():
        payload = sources._drive_input(alias, mapping)
        remote = sources.master_rows(payload['values'])
        require(len({r['id'] for r in rows}) == len(rows) == len(remote), 'SOURCE_COUNT')
        check = checks.compare_matches(rows, remote, 'drive:' + alias, complete=True, sensitive=True)
        require(check['outcome'] == 'PASS' and check['count'] == len(rows), 'SOURCE_MISMATCH')
        meta = before[alias]
        observed = now()
        require(timestamp(meta['modifiedTime']) <= timestamp(observed), 'SOURCE_TIME_ORDER')
        records[alias] = dict(version=meta['version'], modified_at=meta['modifiedTime'], observed_at=observed)
    require(before == revisions(), 'SOURCE_CHANGED_DURING_READ')
    require(git(root, 'rev-parse', 'HEAD').decode().strip() == commit, 'BASE_SHA')
    tree = git(root, 'rev-parse', commit + '^{tree}').decode().strip()
    generated = now()
    require(all(timestamp(r['observed_at']) <= timestamp(generated) for r in records.values()), 'CLOCK')
    return dict(schema='KVL_DEPLOYMENT_V2', repository='kvolleylab/kvolleylab',
                commit=commit, tree=tree, generated_at=generated, sources=records, exports=exports)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--commit', required=True)
    args = parser.parse_args()
    try:
        manifest = prepare(Path.cwd(), args.commit)
    except Exception:
        # Never print private source paths, response content, or provider exceptions.
        raise SystemExit('Deployment evidence unavailable. No manifest generated.') from None
    print(json.dumps(manifest, sort_keys=True, separators=(',', ':')))
