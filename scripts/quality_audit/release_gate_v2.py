"""Read-only consumer of a complete v2 audit artifact for future deployment use.

This does not deploy, configure GitHub protections, or activate enforcement.
The caller must obtain artifacts from the trusted workflow/run and supply the
intended release identity independently. Hashes detect corruption, not forgery
by an actor able to replace both the evidence and its hashes.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

from .pipeline_v2 import IDENTITY_KEYS, VERSION, canonical, digest, file_digest, valid_timing, validate_manifest

REQUIRED_FILES = ('report.json', 'report.md', 'state.json')
MAX_ARTIFACT_BYTES = 12_000_000


class Rejected(ValueError):
    """Only fixed reason codes may cross the public output boundary."""


def require(condition, code):
    if not condition:
        raise Rejected(code)


def validate_expected(expected):
    require(set(expected) == set(IDENTITY_KEYS), 'EXPECTED_IDENTITY_INVALID')
    require(expected['version'] == VERSION and type(expected['live']) is bool,
            'EXPECTED_IDENTITY_INVALID')
    for key in ('commit_sha', 'tree_sha', 'head_sha', 'base_sha'):
        require(isinstance(expected[key], str) and re.fullmatch(r'[0-9a-f]{40}', expected[key]),
                'EXPECTED_IDENTITY_INVALID')
    for key in ('implementation_digest', 'manifest_digest'):
        require(isinstance(expected[key], str) and re.fullmatch(r'[0-9a-f]{64}', expected[key]),
                'EXPECTED_IDENTITY_INVALID')
    require(isinstance(expected['run_id'], str) and bool(expected['run_id']) and
            len(expected['run_id']) <= 200, 'EXPECTED_IDENTITY_INVALID')


def same_identity(actual, expected):
    # Canonical bytes distinguish JSON true from 1 (Python equality does not).
    return isinstance(actual, dict) and canonical(actual) == canonical(expected)


def required_check_ids(manifest):
    """Bind the exact atomic and compatibility IDs to the trusted plan digest.

    Derived legacy IDs add coverage summaries; they never replace atomic IDs.
    This matches the versioned aggregation contract, not counts supplied by an
    artifact whose fields might have been edited and re-sealed together.
    """
    require(isinstance(manifest, list) and bool(manifest), 'MANIFEST_INVALID')
    validate_manifest(manifest)
    require(all(isinstance(stage.get('kind'), str) and stage['kind'] and
                all(isinstance(cid, str) and cid for cid in stage['check_ids'])
                for stage in manifest), 'MANIFEST_INVALID')
    required = [cid for stage in manifest for cid in stage['check_ids']]
    kinds = {stage['kind'] for stage in manifest}
    if 'node-profile' in kinds:
        required.append('regression:player-profile-coverage.test.mjs')
    if {'python', 'ui'} <= kinds:
        required += ['regression:python', 'ui:runner', 'audit:execution']
    require(len(set(required)) == len(required), 'MANIFEST_INVALID')
    return required


def _verify(directory, expected):
    validate_expected(expected)
    directory = Path(directory)
    require(not directory.is_symlink() and directory.is_dir(), 'ARTIFACT_MISSING_OR_INVALID')
    files = {name: directory / name for name in (*REQUIRED_FILES, 'report-seal.json', 'release-gate.json')}
    for path in files.values():
        require(not path.is_symlink() and path.is_file() and
                0 < path.stat().st_size <= MAX_ARTIFACT_BYTES, 'ARTIFACT_MISSING_OR_INVALID')
    gate = json.loads(files['release-gate.json'].read_text())
    seal = json.loads(files['report-seal.json'].read_text())
    require(isinstance(gate, dict) and isinstance(seal, dict), 'ARTIFACT_SCHEMA_INVALID')
    require(same_identity(gate.get('identity'), expected), 'GATE_IDENTITY_MISMATCH')
    require(gate.get('outcome') == 'PASS' and gate.get('blockers') == [], 'GATE_NOT_PASS')
    require(gate.get('report_seal_sha256') == file_digest(files['report-seal.json']), 'SEAL_DIGEST_MISMATCH')
    require(set(seal) == set(REQUIRED_FILES), 'REQUIRED_REPORT_FILES_MISMATCH')
    for name in REQUIRED_FILES:
        require(seal[name] == file_digest(files[name]), 'REPORT_DIGEST_MISMATCH')

    report = json.loads(files['report.json'].read_text())
    state = json.loads(files['state.json'].read_text())
    # A hash over bytes does not make malformed JSON or an empty Markdown report valid.
    require(bool(files['report.md'].read_text(encoding='utf-8').strip()), 'REPORT_MARKDOWN_INVALID')
    require(isinstance(report, dict) and isinstance(state, dict), 'REPORT_SCHEMA_INVALID')
    require(same_identity(report.get('identity'), expected), 'REPORT_IDENTITY_MISMATCH')
    require(report.get('schema_version') == 2 and report.get('mode') == 'READ_ONLY' and
            report.get('github_sha') == expected['commit_sha'] and
            report.get('runtime', {}).get('audit_code_sha256') == expected['implementation_digest'],
            'REPORT_SCHEMA_INVALID')
    require(canonical(report.get('gate')) == canonical({'enforced': True, 'outcome': 'PASS', 'blockers': []}) and
            report.get('execution_status') == 'COMPLETE', 'REPORT_GATE_NOT_PASS')

    manifest = report.get('manifest')
    require(digest(manifest) == expected['manifest_digest'], 'MANIFEST_DIGEST_MISMATCH')
    required_ids = required_check_ids(manifest)

    checks, coverage = report.get('checks'), report.get('coverage')
    require(isinstance(checks, list) and bool(checks) and isinstance(coverage, dict), 'COVERAGE_INVALID')
    require(type(coverage.get('required_count')) is int and
            type(coverage.get('observed_count')) is int and
            coverage['required_count'] == coverage['observed_count'] == len(checks) and
            coverage.get('nonpass_ids') == [], 'COVERAGE_INVALID')
    ids = []
    for row in checks:
        require(isinstance(row, dict) and isinstance(row.get('id'), str) and row['id'], 'CHECK_SCHEMA_INVALID')
        ids.append(row['id'])
        require(row.get('outcome') == 'PASS' and row.get('complete') is True, 'CHECK_NOT_PASS')
        require(type(row.get('count')) is int and row['count'] >= 0 and valid_timing(row), 'CHECK_SCHEMA_INVALID')
    require(len(set(ids)) == len(ids), 'CHECK_ID_DUPLICATE')
    require(Counter(ids) == Counter(required_ids), 'REQUIRED_CHECK_SET_MISMATCH')
    require(canonical(report.get('summary')) == canonical(dict(Counter(row['outcome'] for row in checks))), 'SUMMARY_MISMATCH')

    stages = report.get('stages')
    require(isinstance(stages, list) and bool(stages) and len(stages) <= len(checks), 'STAGE_INVALID')
    stage_ids = []
    for stage in stages:
        require(isinstance(stage, dict) and isinstance(stage.get('stage_id'), str) and
                stage['stage_id'] and stage.get('execution_status') == 'COMPLETE' and
                stage.get('error_kind') is None and valid_timing(stage), 'STAGE_INVALID')
        stage_ids.append(stage['stage_id'])
    require(len(set(stage_ids)) == len(stage_ids), 'STAGE_ID_DUPLICATE')
    require(Counter(stage_ids) == Counter(stage['id'] for stage in manifest), 'REQUIRED_STAGE_SET_MISMATCH')

    findings = report.get('findings')
    require(isinstance(findings, list) and type(state.get('schema_version')) is int and state['schema_version'] == 1 and
            isinstance(state.get('findings'), dict) and isinstance(state.get('operations'), dict),
            'FINDING_STATE_INVALID')
    by_id = {}
    for item in findings:
        require(isinstance(item, dict) and isinstance(item.get('id'), str) and item['id'] and
                item['id'] not in by_id, 'FINDING_STATE_INVALID')
        require(item.get('verification') == 'RESOLVED', 'UNRESOLVED_FINDING')
        by_id[item['id']] = item
    require(canonical(by_id) == canonical(state['findings']), 'FINDING_STATE_MISMATCH')
    return {'outcome': 'PASS', 'check_count': len(checks), 'blockers': []}


def verify_report_directory(directory, expected):
    """Return a sanitized decision; malformed/missing evidence always blocks."""
    try:
        return _verify(directory, expected)
    except Rejected as exc:
        return {'outcome': 'BLOCKED', 'blockers': [str(exc)]}
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError):
        return {'outcome': 'BLOCKED', 'blockers': ['ARTIFACT_MALFORMED_OR_UNREADABLE']}


def main(argv=None):
    parser = argparse.ArgumentParser(description='Verify a trusted audit artifact; no deployment is performed.')
    parser.add_argument('--report-dir', required=True)
    for name in ('commit', 'tree', 'head', 'base', 'implementation-digest', 'manifest-digest', 'run-id'):
        parser.add_argument('--' + name, required=True)
    parser.add_argument('--live', action='store_true')
    args = parser.parse_args(argv)
    expected = dict(version=VERSION, commit_sha=args.commit, tree_sha=args.tree, head_sha=args.head,
                    base_sha=args.base, implementation_digest=args.implementation_digest,
                    manifest_digest=args.manifest_digest, run_id=args.run_id, live=args.live)
    result = verify_report_directory(args.report_dir, expected)
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result['outcome'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
