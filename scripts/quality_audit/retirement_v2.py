"""Read-only, narrow evidence contract for one non-data VNL placeholder.

This module does not retire files, waive JSON parsing, or grant publication
approval. ``candidate_manifest()`` only proposes a contract. A caller may count
an APPLIED contract only after the original path is absent from both disk and
HEAD, the exact bytes are archived in HEAD, historical Git objects are verified,
and the complete prior match survives in the two pinned live replacements.

The manifest has schema_version, retirement_id, status, original, prior_valid,
archive and replacements fields. All fields except status are pinned below.
Changing a replacement or retirement target requires a reviewed contract update;
editing the supplied manifest alone cannot authorize a different source. The
committed adapter additionally verifies the installed manifest against HEAD;
only that adapter can issue proof consumed by the narrow finding lifecycle.
"""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import subprocess

from .core import check, finding


CONTRACT = {
    'schema_version': 1,
    'retirement_id': 'KVL-VNL-2026-MEN-PLACEHOLDER-V1',
    'original': {
        'path': 'data/master/vnl-2026-men-matches-v2.json',
        'introduced_commit': '3a63e7c10821c011b4367d9274afa12e2fbcd990',
        'blob': '311c8dd0658759f372c9be9a2065c327fdb1a203',
        'sha256': '83acce8cff053ecb1dd5f36bf2fad7bc51ee4720e1d17b0c43afa1b029264ec3',
        'bytes': 11,
    },
    'prior_valid': {
        'commit': '33a0d11281fe41b77f79898bdd00693548fcced3',
        'blob': '32cfe19a00bca345748c4274b185f9321a9f13cb',
        'sha256': 'ea235c6a58dbcfc4a757280f19fea938f78f0a42a2e57e01656d79df75562ab7',
        'bytes': 876,
        'match_count': 1,
        'competition_id': 'KVL-COMP-000001',
        'timezone': 'Asia/Seoul',
    },
    'archive': {'path': 'archive/retired-inputs/vnl-2026-men-matches-v2.placeholder.txt'},
    'replacements': {
        'legacy': {
            'path': 'data/matches/vnl-2026-men.json',
            'sha256': 'cfc9952cf3973e09273f9ab46271160bfec1dc36ce25009aa325ddd40d753a63',
            'match_count': 78,
        },
        'engine': {
            'path': 'data/competitions/vnl-men-2026/data.json',
            'sha256': '94ae2407656360ed48e7d71f9ea144765b634282f375541b3b9d24877a998f18',
            'match_count': 116,
        },
    },
}

_MAX_BYTES = 16 * 1024 * 1024
_RUNTIME_SUFFIXES = {'.html', '.js', '.mjs', '.cjs', '.jsx', '.ts', '.tsx',
                     '.py', '.sh', '.yml', '.yaml', '.json', '.toml', '.css'}
_DOCUMENT_RUNTIME_SUFFIXES = _RUNTIME_SUFFIXES - {'.json'}
_SELF = 'scripts/quality_audit/retirement_v2.py'
_MANIFEST = 'config/quality-audit/retired-inputs-v1.json'


class _InvalidEvidence(Exception):
    pass


def candidate_manifest(root=None):
    """Return a non-operative proposal; never inspect or modify source data."""
    return dict(deepcopy(CONTRACT), status='PROPOSED')


def _git(root, *args):
    try:
        result = subprocess.run(['git', '-C', str(root), *args],
                                capture_output=True, timeout=15, check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise _InvalidEvidence('HISTORY_UNAVAILABLE') from None
    if result.returncode or len(result.stdout) > _MAX_BYTES:
        raise _InvalidEvidence('HISTORY_UNAVAILABLE')
    return result.stdout


def _safe_path(root, name):
    if (not isinstance(name, str) or not name or '\\' in name or '\0' in name
            or ':' in name or PurePosixPath(name).is_absolute()
            or any(p in {'', '.', '..'} for p in name.split('/'))):
        raise _InvalidEvidence('UNSAFE_PATH')
    value = root
    for part in name.split('/'):
        value = value / part
        if value.is_symlink():
            raise _InvalidEvidence('UNSAFE_PATH')
    if not value.resolve().is_relative_to(root):
        raise _InvalidEvidence('UNSAFE_PATH')
    return value


def _read(root, name):
    path = _safe_path(root, name)
    try:
        if not path.is_file() or path.stat().st_size > _MAX_BYTES:
            raise _InvalidEvidence('FILE_UNAVAILABLE')
        return path.read_bytes()
    except OSError:
        raise _InvalidEvidence('FILE_UNAVAILABLE') from None


def _digest(raw):
    return sha256(raw).hexdigest()


def _require(condition, code):
    if not condition:
        raise _InvalidEvidence(code)


def _object(root, commit, path, metadata):
    blob = _git(root, 'rev-parse', f'{commit}:{path}').decode().strip()
    raw = _git(root, 'show', f'{commit}:{path}')
    _require(blob == metadata['blob'] and len(raw) == metadata['bytes']
             and _digest(raw) == metadata['sha256'], 'HISTORICAL_OBJECT_MISMATCH')
    return raw


def _committed_file(root, path, raw):
    entry = _git(root, 'ls-tree', '-z', 'HEAD', '--', path).rstrip(b'\0')
    _require(bool(entry), 'COMMITTED_FILE_MISSING')
    fields = entry.split(b'\t', 1)[0].split()
    _require(len(fields) == 3 and fields[0] in {b'100644', b'100755'}
             and fields[1] == b'blob', 'COMMITTED_FILE_NOT_REGULAR')
    _require(_git(root, 'show', f'HEAD:{path}') == raw, 'COMMITTED_BYTES_MISMATCH')


def _json(raw):
    def unique_object(pairs):
        value = {}
        for key, item in pairs:
            if key in value:
                raise ValueError('duplicate key')
            value[key] = item
        return value

    def reject_constant(value):
        raise ValueError('non-finite value')

    try:
        return json.loads(raw, object_pairs_hook=unique_object, parse_constant=reject_constant)
    except (ValueError, UnicodeError):
        raise _InvalidEvidence('INVALID_EVIDENCE_JSON') from None


def _matches(payload, id_key, count):
    _require(isinstance(payload, dict) and isinstance(payload.get('matches'), list),
             'MATCH_COLLECTION_INVALID')
    rows = payload['matches']
    _require(len(rows) == count and count > 0, 'MATCH_COUNT_MISMATCH')
    _require(all(isinstance(row, dict) and isinstance(row.get(id_key), str)
                 and row[id_key] for row in rows), 'MATCH_ID_INVALID')
    mapped = {row[id_key]: row for row in rows}
    _require(len(mapped) == len(rows), 'MATCH_ID_DUPLICATE')
    return mapped


def _runtime_references(root, original):
    """Conservative literal scan, not dynamic URL or external-consumer analysis.

    Historical reports and test fixtures may name the retired input. Executable
    pages/scripts/configuration inside docs or archive are still runtime inputs
    and must not be exempted merely because of their directory.
    """
    names = _git(root, 'ls-files', '-z').decode('utf-8').split('\0')
    head_names = set(_git(root, 'ls-tree', '-r', '--name-only', '-z', 'HEAD').decode('utf-8').split('\0'))
    needles = [original.encode(), PurePosixPath(original).name.encode()]
    for name in sorted(set(names) | head_names):
        suffix = PurePosixPath(name).suffix.lower()
        if (not name or name.startswith('tests/')
                or name in {_SELF, _MANIFEST}
                or suffix not in _RUNTIME_SUFFIXES
                or (name.startswith(('docs/', 'archive/'))
                    and suffix not in _DOCUMENT_RUNTIME_SUFFIXES)):
            continue
        raw = _read(root, name)
        _require(not any(needle in raw for needle in needles), 'RUNTIME_REFERENCE_PRESENT')
        if name in head_names:
            committed = _git(root, 'show', f'HEAD:{name}')
            _require(not any(needle in committed for needle in needles), 'RUNTIME_REFERENCE_PRESENT')


def validate_retirement(root, manifest):
    """Validate evidence without writes; return only sanitized fixed metadata.

    PASS proves this narrow retirement contract, not the full audit or release.
    A proposed, malformed, missing or unverifiable contract can never pass.
    The caller must retain ordinary JSON/publication checks on all live inputs.
    """
    result = {'retirement_id': CONTRACT['retirement_id'], 'outcome': 'FAIL',
              'blockers': [], 'preserved_prior_matches': 0,
              'original_path': CONTRACT['original']['path']}
    try:
        _require(isinstance(manifest, dict), 'MANIFEST_INVALID')
        expected = dict(deepcopy(CONTRACT), status=manifest.get('status'))
        _require(json.dumps(manifest, sort_keys=True, allow_nan=False)
                 == json.dumps(expected, sort_keys=True, allow_nan=False), 'MANIFEST_CONTRACT_MISMATCH')
        _require(manifest.get('status') in {'PROPOSED', 'APPLIED'}, 'MANIFEST_STATUS_INVALID')
        # No synthetic PASS can be obtained by submitting an unapplied proposal.
        if manifest['status'] == 'PROPOSED':
            result.update(outcome='NOT VERIFIED', blockers=['PROPOSAL_NOT_APPLIED'])
            return result
        root = Path(root).resolve(strict=True)
        original, prior = CONTRACT['original'], CONTRACT['prior_valid']
        origin = _safe_path(root, original['path'])
        _require(not origin.exists(), 'ORIGINAL_STILL_PRESENT')
        head_names = _git(root, 'ls-tree', '-r', '--name-only', '-z', 'HEAD').split(b'\0')
        _require(original['path'].encode() not in head_names, 'ORIGINAL_STILL_IN_HEAD')
        _git(root, 'merge-base', '--is-ancestor', prior['commit'], original['introduced_commit'])
        _git(root, 'merge-base', '--is-ancestor', original['introduced_commit'], 'HEAD')
        placeholder = _object(root, original['introduced_commit'], original['path'], original)
        _require(placeholder == b'PLACEHOLDER', 'NON_PLACEHOLDER_RETIREMENT_FORBIDDEN')
        previous = _json(_object(root, prior['commit'], original['path'], prior))
        _require(previous.get('competition_id') == prior['competition_id']
                 and previous.get('timezone') == prior['timezone'], 'PRIOR_METADATA_MISMATCH')
        prior_rows = _matches(previous, 'match_id', prior['match_count'])
        archive_path = CONTRACT['archive']['path']
        _require(PurePosixPath(archive_path).suffix.lower() != '.json', 'ARCHIVE_MUST_BE_NON_JSON')
        archive = _read(root, archive_path)
        _require(archive == placeholder, 'ARCHIVE_BYTES_MISMATCH')
        _committed_file(root, archive_path, archive)
        _require(_git(root, 'rev-parse', f'HEAD:{archive_path}').decode().strip() == original['blob'],
                 'ARCHIVE_BLOB_MISMATCH')
        rows = {}
        for kind, metadata in CONTRACT['replacements'].items():
            raw = _read(root, metadata['path'])
            _require(_digest(raw) == metadata['sha256'], 'REPLACEMENT_DIGEST_MISMATCH')
            _committed_file(root, metadata['path'], raw)
            rows[kind] = _matches(_json(raw), 'match_id' if kind == 'legacy' else 'id',
                                  metadata['match_count'])
        for match_id, row in prior_rows.items():
            _require(rows['legacy'].get(match_id) == row, 'PRIOR_ROW_NOT_PRESERVED')
            engine = rows['engine'].get(match_id)
            _require(isinstance(engine, dict), 'ENGINE_ROW_MISSING')
            _require(engine.get('date') == row.get('date_kst')
                     and engine.get('time') == row.get('time_kst')
                     and engine.get('home', {}).get('name') == row.get('home', {}).get('name_ko')
                     and engine.get('away', {}).get('name') == row.get('away', {}).get('name_ko')
                     and engine.get('score', {}).get('home') == row.get('score', {}).get('home_sets')
                     and engine.get('score', {}).get('away') == row.get('score', {}).get('away_sets'),
                     'ENGINE_ROW_MISMATCH')
        _runtime_references(root, original['path'])
        result.update(outcome='PASS', preserved_prior_matches=len(prior_rows))
    except _InvalidEvidence as error:
        result['blockers'] = [str(error)]
    except (OSError, ValueError, KeyError, TypeError, AttributeError, UnicodeError):
        result['blockers'] = ['EVIDENCE_UNAVAILABLE_OR_MALFORMED']
    return result


def _retirement_result_check(evidence):
    scope = 'security:retirement'
    findings = []
    if evidence['outcome'] != 'PASS':
        findings.append(finding('RETIREMENT_EVIDENCE', scope, evidence['original_path'],
                                severity='P1', status='NOT VERIFIED' if evidence['outcome'] == 'NOT VERIFIED'
                                else 'CONFIRMED', actual=evidence['blockers'],
                                expected='committed exact-byte archival and preserved original match evidence'))
    return check(scope, evidence['outcome'], findings=findings, count=1,
                 covered=[evidence['original_path']] if evidence['outcome'] == 'PASS' else [],
                 note='One explicit retirement contract; no JSON or publication check exemption.')


def retirement_check(root, manifest):
    """Standalone adapter, without committed-manifest proof for reconciliation."""
    return _retirement_result_check(validate_retirement(root, manifest))


def load_committed_retirement_manifest(root):
    """Read one strict JSON manifest and attest its exact regular-file HEAD bytes.

    This function is read-only. Errors use fixed codes; file contents, exception
    details and local paths never become evidence output.
    """
    try:
        root = Path(root).resolve(strict=True)
        raw = _read(root, _MANIFEST)
        _committed_file(root, _MANIFEST, raw)
        manifest = _json(raw)
        _require(isinstance(manifest, dict), 'MANIFEST_INVALID')
        return manifest, _digest(raw)
    except _InvalidEvidence:
        raise
    except (OSError, ValueError, TypeError):
        raise _InvalidEvidence('MANIFEST_UNAVAILABLE_OR_MALFORMED') from None


def committed_retirement_check(root):
    """Mandatory branch contract: missing or unverifiable evidence cannot pass."""
    try:
        manifest, manifest_digest = load_committed_retirement_manifest(root)
        result = _retirement_result_check(validate_retirement(root, manifest))
        if result['outcome'] == 'PASS':
            result.update(retirement_verified_from_head=True,
                          retirement_contract_id=CONTRACT['retirement_id'],
                          retirement_manifest_sha256=manifest_digest)
        return result
    except _InvalidEvidence as error:
        return _retirement_result_check({
            'outcome': 'FAIL', 'blockers': [str(error)],
            'original_path': CONTRACT['original']['path'],
        })
