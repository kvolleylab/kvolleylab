"""Build pre-deployment bytes in memory, without publishing or approving a release.

A trusted caller must supply the real export callback. Do not copy the checked-out
files into the callback to infer provenance. The callback takes an alias and a
private Drive ID and returns the exact public export bytes keyed by relative path.
Run on the finalized commit before Pages starts. The record belongs in the build
output, never in the commit whose tree it describes. No workflow is enabled here.
"""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re

from .roster_source_v2 import ContractError, file_metadata, require
from .sync_provenance_v2 import MAX_BYTES, PATHS, git, strict_json, timestamp


def _now():
    return datetime.now(timezone.utc).isoformat()


def _head(root, commit):
    require(git(root, 'rev-parse', 'HEAD').decode().strip() == commit, 'HEAD_CHANGED')
    return git(root, 'rev-parse', commit + '^{tree}').decode().strip()


def _observe(bindings, token):
    readings = {}
    for alias in ('cup', 'league'):
        file_id = bindings[alias]
        item = file_metadata(file_id, token)
        require(item.get('id') == file_id and isinstance(item.get('version'), str)
                and re.fullmatch(r'[1-9][0-9]{0,29}', item['version']), 'SOURCE_METADATA')
        readings[alias] = dict(version=item['version'], modified_at=item['modifiedTime'])
    return readings


def _build(root, commit, bindings, token, export_from_source):
    root = Path(root).resolve()
    require(isinstance(commit, str) and re.fullmatch('[0-9a-f]{40}', commit), 'BASE_SHA')
    require(isinstance(token, str) and token.strip(), 'SOURCE_AUTH_MISSING')
    require(isinstance(bindings, dict) and set(bindings) == {'cup', 'league'}
            and all(isinstance(x, str) and re.fullmatch('[A-Za-z0-9_-]{10,200}', x)
                    for x in bindings.values()) and len(set(bindings.values())) == 2, 'SOURCE_MAPPING')
    bindings = dict(bindings)
    tree = _head(root, commit)
    before = _observe(bindings, token)
    data = {}
    for alias in ('cup', 'league'):
        required = {p for p in PATHS if ('/kovo-cup-' in p) == (alias == 'cup')}
        produced = export_from_source(alias, bindings[alias])
        require(isinstance(produced, dict) and set(produced) == required, 'EXPORT_COVERAGE')
        for path in sorted(required):
            raw = produced[path]
            require(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES, 'PUBLIC_EXPORT_TYPE')
            require(isinstance(strict_json(raw), dict), 'EXPORT_FORMAT')
            data[path] = (alias, raw)
    sources = _observe(bindings, token)
    require(sources == before, 'SOURCE_REVISION_CHANGED')
    observed = _now()
    for item in sources.values():
        require(timestamp(item['modified_at']) <= timestamp(observed), 'SOURCE_TIME_ORDER')
        item['observed_at'] = observed
    exports = []
    for path in PATHS:
        local = root / path
        alias, raw = data[path]
        require(local.resolve() == local and local.is_file() and local.stat().st_size == len(raw)
                and local.read_bytes() == raw == git(root, 'show', commit + ':' + path),
                'EXPORT_CONTENT_MISMATCH')
        exports.append(dict(path=path, source=alias, sha256=sha256(raw).hexdigest()))
    require(_head(root, commit) == tree, 'HEAD_CHANGED')
    generated = _now()
    require(timestamp(observed) <= timestamp(generated), 'DEPLOYMENT_TIME_ORDER')
    record = dict(schema='KVL_DEPLOYMENT_V2', repository='kvolleylab/kvolleylab',
                  commit=commit, tree=tree, generated_at=generated, sources=sources, exports=exports)
    return (json.dumps(record, sort_keys=True, separators=(',', ':')) + '\n').encode()


def build_record(root, commit, bindings, token, export_from_source):
    """Return only public fields. Never log or serialize private provider errors."""
    try:
        return _build(root, commit, bindings, token, export_from_source)
    except Exception:
        # An upstream error may include file IDs, paths, raw credentials or rows.
        raise ContractError('DEPLOYMENT_RECORD_INCOMPLETE') from None
