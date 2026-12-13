"""Synthetic acceptance of source coverage and independently verified publish proof.

No private MASTER data or real credentials are fixtures. A green test does not
attest the real source or activate publishing. Run in the ordinary Python shard.
"""
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import unquote
from zipfile import ZipFile

from scripts.quality_audit import roster_source_v2 as roster
from scripts.quality_audit import sync_provenance_v2 as sync
from scripts.quality_audit.core import check
from scripts.quality_audit.pipeline_v2 import safe_check
from scripts.quality_audit.stages_v2 import execute_stage, manifest

ROOT = Path(__file__).resolve().parents[1]


def row(index=1):
    return roster.identity(f'KVL-P-{index:06d}', '합성선수' + str(index), '2000-01-02')


def xlsx(*, formula=False, duplicate=False, extra=None, birth='2000-01-02 00:00:00'):
    out = BytesIO()
    def cell(address, value):
        return f'<c r="{address}" t="inlineStr"><is><t>{value}</t></is></c>'
    header = ''.join(cell(c + '4', v) for c, v in [('A', '선수ID'), ('C', '한글명'), ('G', '생년월일'), ('P', '검수상태')])
    values = [('A', 'KVL-P-000001'), ('C', '합성선수1'), ('G', birth), ('P', '확정')]
    body = ''.join(cell(c + '5', v) for c, v in values)
    if formula:
        body = body.replace('<is><t>KVL-', '<f>PRIVATE()</f><is><t>KVL-')
    if duplicate:
        body += cell('A5', 'KVL-P-000001')
    with ZipFile(out, 'w') as z:
        z.writestr('xl/workbook.xml', f'<workbook xmlns="{roster.NS["m"]}" xmlns:r="{roster.NS["r"]}"><sheets><sheet name="선수마스터" r:id="rId1"/></sheets></workbook>')
        z.writestr('xl/_rels/workbook.xml.rels', '<Relationships><Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>')
        z.writestr('xl/worksheets/sheet1.xml', f'<worksheet xmlns="{roster.NS["m"]}"><sheetData><row r="4">{header}</row><row r="5">{body}</row></sheetData></worksheet>')
        if extra:
            z.writestr(*extra)
    return out.getvalue()


class RosterSourceContracts(unittest.TestCase):
    def setUp(self):
        self.local = [dict(row(i + 1), source=alias) for i, alias in enumerate(roster.SOURCES)]
        self.sources = {alias: roster.source_records([row(i + 1)]) for i, alias in enumerate(roster.SOURCES)}

    def test_complete_exact_source_coverage_passes(self):
        outcome, counts = roster.compare_identities(self.local, self.sources)
        self.assertEqual(outcome, 'PASS')
        self.assertEqual(counts['matched'], len(roster.SOURCES))

    def test_all_source_ids_pending_preserves_count_and_blocks(self):
        payload = dict(range=roster.RANGE, majorDimension='ROWS', values=[roster.IDENTITY_HEADER,
            ['선수', '합성구단', '1', '합성선수', '2000-01-02', 'OH', '', '', '미연결', '', '합성출처']])
        pending = roster.pro_sheet(payload)
        self.assertEqual(pending, dict(rows=[], unresolved_rows=1))
        self.sources['pro-women'] = pending
        outcome, counts = roster.compare_identities(self.local, self.sources)
        self.assertEqual(outcome, 'NOT VERIFIED')
        self.assertEqual(counts['source_unresolved'], 1)
        self.assertEqual(counts['missing'], 1)
        with self.assertRaises(ValueError): roster.source_records([])
        with self.assertRaises(ValueError): roster.source_records([], missing=-1)

    def test_missing_source_missing_id_unknown_dob_and_review_hold_block(self):
        for change in ('source', 'id', 'dob', 'review', 'source_unresolved'):
            sources = deepcopy(self.sources)
            if change == 'source':
                del sources['pro-women']
            elif change == 'id':
                sources['common']['rows'][0]['id'] = 'KVL-P-000010'
            elif change == 'dob':
                sources['common']['rows'][0]['dob'] = ''
                sources['common']['unresolved_rows'] = 1
            elif change == 'review':
                sources['common']['rows'][0]['reviewed'] = False
                sources['common']['unresolved_rows'] = 1
            else:
                sources['common']['unresolved_rows'] = 1
            with self.subTest(change=change):
                self.assertEqual(roster.compare_identities(self.local, sources)[0], 'NOT VERIFIED')

    def test_known_name_or_dob_conflict_fails_even_if_another_source_is_missing(self):
        for key, value in [('name', '다른합성선수'), ('dob', '2001-01-02')]:
            sources = deepcopy(self.sources)
            sources['common']['rows'][0][key] = value
            del sources['pro-women']
            self.assertEqual(roster.compare_identities(self.local, sources)[0], 'FAIL')

    def test_duplicate_source_id_is_never_last_row_wins(self):
        sources = deepcopy(self.sources)
        sources['common']['rows'] *= 2
        with self.assertRaises(roster.ContractError):
            roster.compare_identities(self.local, sources)

    def test_common_workbook_exact_header_and_midnight_normalization(self):
        result = roster.common_xlsx(xlsx())
        self.assertEqual(result, roster.source_records([row()]))

    def test_common_formulas_duplicate_cells_and_zip_bomb_block(self):
        for raw in (xlsx(formula=True), xlsx(duplicate=True), xlsx(extra=('bomb', b'x' * (roster.MAX_BYTES + 1)))):
            with self.assertRaises(roster.ContractError):
                roster.common_xlsx(raw)
        with self.assertRaises(roster.ContractError):
            roster._xml(b'<!DOCTYPE root [<!ENTITY x "private">]><root>&x;</root>')

    def test_national_source_is_scoped_and_preserves_common_conflicts(self):
        sample = row()
        national = dict(sample, source='national')
        sources = {'national': roster.source_records([sample])}
        cases = [national, dict(sample, source='common'), dict(sample, source='pro-men')]
        outcome, counts = roster.compare_identities(cases, sources)
        self.assertEqual((outcome, counts['matched'], counts['missing']), ('NOT VERIFIED', 1, 2))
        sources['common'] = roster.source_records([dict(sample, name='다른선수')])
        self.assertEqual(roster.compare_identities([national], sources)[0], 'FAIL')
        del sources['national']
        self.assertEqual(roster.compare_identities([national], sources)[0], 'FAIL')

    def test_read_failures_identify_stage_without_disclosing_source_or_token(self):
        meta = dict(id='synthetic_roster', mimeType='application/json', version='1',
                    modifiedTime='2026-01-01T00:00:00Z')
        forbidden = b'{"error":{"details":[{"reason":"SERVICE_DISABLED"}]}}'
        for stage, code, body, expected in (
            ('METADATA', 403, forbidden, 'METADATA_SERVICE_DISABLED'),
            ('DOWNLOAD', 403, b'private response', 'DOWNLOAD_HTTP_403'),
            ('REVISION', 404, b'private response', 'REVISION_HTTP_404'),
            ('SHEET_INFO', 401, b'', 'SHEET_INFO_HTTP_401'),
            ('SHEET_VALUES', 429, b'', 'SHEET_VALUES_HTTP_429'),
        ):
            with self.subTest(stage=stage):
                failure = HTTPError('https://private.invalid/secret', code, 'private', {}, BytesIO(body))
                with self.assertRaises(roster.ContractError) as raised:
                    with roster.source_read(stage):
                        raise failure
                self.assertEqual(str(raised.exception), expected)
                evidence = roster.public_evidence({'source_status': {'common': expected, 'national': 'private'}})
                self.assertEqual(evidence['source_status'], {'common': expected})
        with self.assertRaisesRegex(roster.ContractError, '^DOWNLOAD_NETWORK$'):
            roster.read_source('pro-women', {'id': meta['id']}, 'synthetic',
                               fetch=lambda *args, **kwargs: meta,
                               binary=unittest.mock.Mock(side_effect=TimeoutError('private')))

    def test_national_read_uses_bounded_identity_columns_and_checks_revision(self):
        file_id = 'synthetic_national_id'
        meta = dict(id=file_id, mimeType='application/vnd.google-apps.spreadsheet', version='1',
                    modifiedTime='2026-01-01T00:00:00Z')
        tab = dict(title='Player_ID_매칭', gridProperties={'rowCount': 1000})
        header = ['상태', 'Player ID', '선수명', '생년월일']
        record = ['연결완료', 'KVL-P-000001', '합성선수1', '2000-01-02']
        payload = dict(range=roster.NATIONAL_RANGE, majorDimension='ROWS', values=[header, record])
        def fetch(url, *, token):
            if 'drive/v3/files/' in url:
                return meta
            if '/values/' in url:
                self.assertEqual(unquote(url.split('/values/')[1]), roster.NATIONAL_RANGE + '?valueRenderOption=FORMATTED_VALUE')
                return payload
            return dict(spreadsheetId=file_id, sheets=[dict(properties=tab)])
        result = roster.read_source('national', dict(id=file_id), 'synthetic', fetch=fetch)
        self.assertEqual(result['rows'], [row()])
        self.assertEqual(result['proof']['version'], '1')
        tab['gridProperties']['rowCount'] = 1001
        with self.assertRaisesRegex(ValueError, 'NATIONAL_TAB_BOUND'):
            roster.read_source('national', dict(id=file_id), 'synthetic', fetch=fetch)
        for edit in (dict(values=[header, record, record]), dict(range='다른시트!A4:D1000'),
                     dict(values=[header, ['연결완료', 'KVL-I-000001', '다른선수', '2000-01-02']])):
            with self.assertRaises(ValueError):
                roster.national_sheet({**payload, **edit})
        held = roster.national_sheet({**payload, 'values': [header, ['검수중', *record[1:]], ['미연결']]})
        self.assertEqual(held['unresolved_rows'], 2)

    def test_dates_are_not_fuzzily_repaired(self):
        for value in ('2000-01-02 01:00:00', '2000.1.2', '2000-02-30', '01/02/2000', 36527):
            with self.subTest(value=value), self.assertRaises(ValueError):
                roster.dob(value)

    def test_native_pro_range_missing_ids_are_explicit_incomplete_rows(self):
        values = [roster.IDENTITY_HEADER, ['남', '합성팀', '1', '합성선수1', '2000.01.02', 'L', '', 'KVL-P-000001', '확정'],
                  ['남', '합성팀', '2', '합성선수2', '2000-01-02', 'S', '', '', '미연결']]
        payload = {'range': roster.RANGE, 'majorDimension': 'ROWS', 'values': values}
        self.assertEqual(roster.pro_sheet(payload)['unresolved_rows'], 1)
        self.assertEqual(roster.pro_sheet(payload)['rows'][0]['dob'], '2000-01-02')
        for edit in ({'range': "'개인메모'!A1:Z300"}, {'majorDimension': 'COLUMNS'}, {'values': values * 100}):
            with self.assertRaises(roster.ContractError):
                roster.pro_sheet({**payload, **edit})
        for status in ('검수중', '알 수 없는 상태', '기존 Player_ID 재확인', ''):
            changed = deepcopy(payload)
            changed['values'][1][8] = status
            self.assertEqual(roster.pro_sheet(changed)['unresolved_rows'], 2)

    def test_all_existing_loader_inputs_are_inventoried_without_deduplication(self):
        local, counts = roster.local_census(ROOT)
        self.assertEqual(set(counts), set(roster.INPUTS))
        self.assertEqual(sum(counts.values()), len(local))
        self.assertGreater(len(local), 2000)
        self.assertEqual(set(r['source'] for r in local), set(roster.SOURCES))
        self.assertGreater(len(local), len({r['id'] for r in local}))
        international = [r for r in local if r['source'] == 'international']
        self.assertTrue(international and all(r['id'].startswith('KVL-I-') for r in international))

    def test_new_loader_input_is_not_silently_omitted(self):
        original = Path.read_text
        def read(path, *args, **kwargs):
            result = original(path, *args, **kwargs)
            return result + "\n// data/master/synthetic_new_source.json" if path.name == 'player-search-v2.js' else result
        with patch.object(Path, 'read_text', read), self.assertRaisesRegex(roster.ContractError, 'CATALOG_INPUT_SCOPE'):
            roster.local_census(ROOT)

    def test_international_legacy_number_never_joins_domestic_source(self):
        self.local.append(dict(roster.identity('KVL-I-000001', '해외합성선수', '1990-01-01'), source='international'))
        result, counts = roster.compare_identities(self.local, self.sources)
        self.assertEqual(result, 'NOT VERIFIED')
        self.assertEqual(counts['conflicts'], 0)
        self.assertEqual(counts['missing'], 1)

    def test_malformed_or_duplicate_config_and_token_injection_rejected(self):
        for value in ([], {'private': {'id': 'synthetic_id123'}}, {'common': {'id': '../password'}},
                      {'common': {'id': 'synthetic_id123', 'range': 'A:Z'}},
                      {'common': {'id': 'synthetic_id123'}, 'pro-men': {'id': 'synthetic_id123'}}):
            with patch.dict(os.environ, {'KVL_AUDIT_ROSTER_MAP': json.dumps(value)}, clear=True), self.assertRaises(ValueError):
                roster.mapping_from_env('KVL_AUDIT_ROSTER_MAP', roster.SOURCES)
        for token in ('', 'a\nb', 'a b', 'x' * 8193):
            with patch.dict(os.environ, {'KVL_GOOGLE_ACCESS_TOKEN': token}, clear=True), self.assertRaises(ValueError):
                roster.access_token()

    def test_source_version_change_during_read_blocks(self):
        raw, file_id = xlsx(), 'synthetic_common_123'
        meta = dict(id=file_id, mimeType='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    size=str(len(raw)), version='1', modifiedTime='2026-01-01T00:00:00Z')
        calls = []
        def fetch(url, *, token):
            self.assertEqual(token, 'synthetic-token')
            self.assertTrue(url.startswith('https://www.googleapis.com/drive/v3/files/' + file_id))
            calls.append(url)
            return {**meta, 'version': str(len(calls))}
        with self.assertRaisesRegex(roster.ContractError, 'SOURCE_CHANGED_DURING_READ'):
            roster.read_source('common', {'id': file_id}, 'synthetic-token', fetch=fetch, binary=lambda *_: raw)

    def test_source_hash_revision_and_times_survive_without_private_file_ids(self):
        raw, file_id = xlsx(), 'PRIVATE_FILE_ID_123'
        meta = dict(id=file_id, mimeType='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    size=str(len(raw)), version='1', modifiedTime='2026-01-01T00:00:00Z')
        source = roster.read_source('common', {'id': file_id}, 'PRIVATE_TOKEN',
                                    fetch=lambda *a, **kw: meta, binary=lambda *_: raw)
        result = check('drive:roster-full', 'NOT VERIFIED')
        result['evidence'] = {'source_proofs': {'common': dict(source['proof'], id=file_id, token='PRIVATE_TOKEN')}}
        safe = safe_check(result)['evidence']['source_proofs']['common']
        self.assertEqual(safe['version'], '1')
        self.assertEqual(len(safe['normalized_sha256']), 64)
        self.assertEqual(set(safe), {'normalized_sha256', 'version', 'modified_at', 'observed_at'})
        self.assertNotIn('PRIVATE', json.dumps(safe))
        for key, invalid in [('normalized_sha256', 'PRIVATE_DIGEST'), ('version', 'PRIVATE_VERSION'),
                             ('modified_at', 'PRIVATE_TIMESTAMP'), ('observed_at', '2026-99-01T00:00:00Z')]:
            result['evidence']['source_proofs']['common'] = {**source['proof'], key: invalid}
            self.assertEqual(safe_check(result)['evidence']['source_proofs'], {})
        for invalid in ('PRIVATE_TIMESTAMP', '2026-99-01T00:00:00Z', '2099-01-01T00:00:00Z'):
            with self.assertRaisesRegex(roster.ContractError, 'SOURCE_METADATA'):
                roster.file_metadata(file_id, 'PRIVATE_TOKEN', fetch=lambda *a, **kw: dict(meta, modifiedTime=invalid))

    def test_absent_ci_auth_never_reuses_manual_exports(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(roster, 'read_source') as read:
            result = roster.roster_source_check(ROOT, live=True)
        read.assert_not_called()
        self.assertEqual(result['outcome'], 'NOT VERIFIED')
        self.assertFalse(result['evidence']['authenticated_read'])

    def test_empty_github_secret_preserves_census_without_token_or_source_reads(self):
        expected, _ = roster.local_census(ROOT)
        for env in ({}, {'KVL_AUDIT_ROSTER_MAP': ''}, {'KVL_AUDIT_ROSTER_MAP': '{}'}):
            with self.subTest(env=env), patch.dict(os.environ, env, clear=True), \
                    patch.object(roster, 'access_token') as token, patch.object(roster, 'read_source') as read:
                result = safe_check(roster.roster_source_check(ROOT, live=True))
            token.assert_not_called()
            read.assert_not_called()
            self.assertEqual(result['outcome'], 'NOT VERIFIED')
            self.assertFalse(result['complete'])
            self.assertEqual(result['count'], len(expected))
            self.assertEqual(result['evidence']['comparison']['missing'], len(expected))
            self.assertEqual(result['evidence']['source_status'],
                             {alias: 'NOT_CONFIGURED_OR_NOT_READ' for alias in roster.SOURCES})

    def test_invalid_secret_preserves_local_count_and_sanitizes_error(self):
        expected, _ = roster.local_census(ROOT)
        for raw in ('PRIVATE_BAD_CONFIG', ' ', 'null', '[]', 'x' * 8193,
                    '{"common":{"id":"synthetic_id123"},"common":{"id":"synthetic_id456"}}',
                    '{"common":{"id":"synthetic_id123","id":"synthetic_id456"}}'):
            with self.subTest(raw=raw[:30]), patch.dict(os.environ, {'KVL_AUDIT_ROSTER_MAP': raw}, clear=True), \
                    patch.object(roster, 'access_token') as token, patch.object(roster, 'read_source') as read:
                result = safe_check(roster.roster_source_check(ROOT, live=True))
            token.assert_not_called()
            read.assert_not_called()
            self.assertEqual(result['outcome'], 'NOT VERIFIED')
            self.assertEqual(result['count'], len(expected))
            self.assertEqual(result['evidence']['reason'], 'SOURCE_MAPPING')
            self.assertNotIn('PRIVATE', json.dumps(result))
            self.assertEqual(set(result['evidence']['source_status']), set(roster.SOURCES))

    def test_real_stage_emits_each_old_required_id_once_and_checkpoints_timing(self):
        stage = next(s for s in manifest(ROOT) if s['id'] == 'limitations')
        results = []
        with patch.dict(os.environ, {}, clear=True):
            execute_stage(ROOT, stage, results.append, 'a' * 40, live=False)
        self.assertEqual([r['id'] for r in results], stage['check_ids'])
        for result in results[:2]:
            self.assertIn('started_at', result)
            self.assertIn('finished_at', result)
            self.assertNotEqual(result['outcome'], 'PASS')

    def test_source_evidence_drops_all_private_values_and_untrusted_keys(self):
        result = check('drive:roster-full', 'NOT VERIFIED')
        result['evidence'] = dict(secret='PRIVATE_TOKEN', reason='PRIVATE_TOKEN',
            source_status={'private-master': 'PRIVATE_TOKEN', 'common': 'PRIVATE_TOKEN'},
            input_counts={'PRIVATE_MASTER': 42}, comparison={'total': 3, 'name': 'PRIVATE_NAME', 'missing': 'PRIVATE_TOKEN'})
        safe = safe_check(result)
        self.assertNotIn('PRIVATE', json.dumps(safe))
        self.assertEqual(safe['evidence']['comparison'], {'total': 3})


class DeploymentProvenanceContracts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        subprocess.run(['git', 'init', '-q'], cwd=self.root, check=True)
        for path in sync.PATHS:
            target = self.root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b'{"synthetic":true}\n')
        subprocess.run(['git', 'add', '.'], cwd=self.root, check=True)
        subprocess.run(['git', '-c', 'user.name=Synthetic', '-c', 'user.email=synthetic@example.invalid',
                        'commit', '-qm', 'Synthetic deployment'], cwd=self.root, check=True)
        self.sha = sync.git(self.root, 'rev-parse', 'HEAD').decode().strip()
        self.tree = sync.git(self.root, 'rev-parse', 'HEAD^{tree}').decode().strip()
        self.build = dict(url='https://api.github.com/repos/kvolleylab/kvolleylab/pages/builds/1234',
                          status='built', commit=self.sha, error={'message': None},
                          created_at='2026-12-01T01:03:00Z', updated_at='2026-12-01T01:04:00Z')
        self.sources = {name: dict(version='2', modifiedTime='2026-12-01T01:00:00Z') for name in ('cup', 'league')}
        self.public = {path: (self.root / path).read_bytes() for path in sync.PATHS}
        self.manifest = dict(schema='KVL_DEPLOYMENT_V2', repository='kvolleylab/kvolleylab', commit=self.sha,
            tree=self.tree, generated_at='2026-12-01T01:02:00Z',
            sources={name: dict(version='2', modified_at=s['modifiedTime'], observed_at='2026-12-01T01:01:00Z')
                     for name, s in self.sources.items()},
            exports=[dict(path=p, source='cup' if '/kovo-cup-' in p else 'league', sha256=sha256(b).hexdigest())
                     for p, b in self.public.items()])
        self.now = datetime(2026, 12, 1, 1, 5, tzinfo=timezone.utc)

    def verify(self):
        return sync.verify_sync(self.root, self.sha, json.dumps(self.manifest).encode(), self.build,
                                self.sources, self.public, now=self.now)

    def generate(self, exports=None, metadata=None, bindings=None):
        from scripts.quality_audit import deployment_record_v2 as record
        def observe(key, token):
            return dict(self.sources[key.split('_')[0]], id=key, private='not-for-output')
        def export(alias, key):
            return {p: v for p, v in self.public.items() if ('/kovo-cup-' in p) == (alias == 'cup')}
        with patch.object(record, 'file_metadata', side_effect=metadata or observe), \
                patch.object(record, '_now', side_effect=['2026-12-01T01:01:00Z', '2026-12-01T01:02:00Z']):
            return record.build_record(self.root, self.sha, bindings or dict(
                cup='cup_private_id', league='league_private_id'), 'test-credential', exports or export)

    def test_record_round_trip_with_independent_consumer(self):
        raw = self.generate()
        self.assertEqual(json.loads(raw), self.manifest)
        self.assertNotIn(b'private_id', raw)
        self.assertNotIn(b'not-for-output', raw)
        self.assertNotIn(b'test-credential', raw)
        self.assertEqual(sync.verify_sync(self.root, self.sha, raw, self.build,
                         self.sources, self.public, now=self.now)['export_count'], 4)
        self.assertEqual(sync.git(self.root, 'status', '--porcelain'), b'')

    def test_source_changes_during_export(self):
        versions = iter(['2', '2', '3', '2'])
        def observe(key, token):
            return dict(self.sources['cup'], id=key, version=next(versions))
        with self.assertRaises(roster.ContractError):
            self.generate(metadata=observe)

    def test_no_record_for_shared_binding_or_missing_export(self):
        with self.assertRaises(roster.ContractError):
            self.generate(bindings=dict(cup='same_private', league='same_private'))
        with self.assertRaises(roster.ContractError):
            self.generate(exports=lambda a, k: {})

    def test_rejects_changed_checkout_and_uncommitted_source_bytes(self):
        path = sync.PATHS[0]
        (self.root / path).write_bytes(b'{"changed":1}')
        with self.assertRaises(roster.ContractError):
            self.generate()
        self.public[path] = (self.root / path).read_bytes()
        with self.assertRaises(roster.ContractError):
            self.generate()

    def test_private_upstream_error_not_returned(self):
        def fail(alias, key):
            raise RuntimeError(key)
        with self.assertRaisesRegex(roster.ContractError, '^DEPLOYMENT_RECORD_INCOMPLETE$'):
            self.generate(exports=fail)

    def test_complete_independently_matching_proof_passes(self):
        self.assertEqual(self.verify()['export_count'], 4)

    def test_missing_duplicate_or_extra_exports_block(self):
        original = deepcopy(self.manifest['exports'])
        for values in (original[:-1], original + original[:1], original[:3] + original[:1],
                       original[:3] + [dict(original[0], path='../../private')]):
            self.manifest['exports'] = values
            with self.assertRaises(roster.ContractError):
                self.verify()

    def test_mixed_commit_tree_base_or_failed_build_block(self):
        original_m, original_b = deepcopy(self.manifest), deepcopy(self.build)
        for target, key, value in [('manifest', 'commit', 'a' * 40), ('manifest', 'tree', 'b' * 40),
                                   ('manifest', 'repository', 'other/repo'), ('build', 'commit', 'c' * 40),
                                   ('build', 'status', 'errored'), ('build', 'error', {'message': 'failed'}),
                                   ('build', 'url', 'https://untrusted.invalid/1234')]:
            self.manifest, self.build = deepcopy(original_m), deepcopy(original_b)
            getattr(self, target)[key] = value
            with self.subTest(target=target, key=key), self.assertRaises(roster.ContractError):
                self.verify()

    def test_modified_live_or_proposed_bytes_do_not_match_same_sha_claim(self):
        path = sync.PATHS[0]
        self.public[path] += b' '
        with self.assertRaisesRegex(roster.ContractError, 'EXPORT_CONTENT_MISMATCH'):
            self.verify()
        self.public[path] = (self.root / path).read_bytes()
        (self.root / path).write_bytes(b'{"different":true}')
        with self.assertRaisesRegex(roster.ContractError, 'EXPORT_CONTENT_MISMATCH'):
            self.verify()

    def test_source_revision_and_modified_time_must_match_actual_provider(self):
        for key, value in [('version', '3'), ('modifiedTime', '2026-12-01T01:00:01Z')]:
            self.sources['cup'] = dict(version='2', modifiedTime='2026-12-01T01:00:00Z')
            self.sources['cup'][key] = value
            with self.assertRaisesRegex(roster.ContractError, 'SOURCE_REVISION_CHANGED'):
                self.verify()

    def test_unordered_future_and_naive_timestamps_block(self):
        for value in ('2026-12-01T01:04:01Z', '2027-01-01T00:00:00Z', '2026-12-01T01:02:00'):
            self.manifest['generated_at'] = value
            with self.assertRaises(roster.ContractError):
                self.verify()
        self.manifest['generated_at'] = '2026-12-01T01:02:00Z'
        self.build['updated_at'] = '2026-12-01T02:00:00Z'
        with self.assertRaises(roster.ContractError):
            self.verify()

    def test_missing_manifest_auth_corrupt_response_and_http_error_never_pass(self):
        for response in (b'<html>not a manifest</html>', b'{"schema":"KVL_DEPLOYMENT_V2"}'):
            with patch.dict(os.environ, {}, clear=True), patch.object(sync, 'public_bytes', return_value=response):
                result = sync.sync_timestamp_check(self.root, self.sha, live=True)
            self.assertEqual(result['outcome'], 'NOT VERIFIED')
        with patch.object(sync, 'public_bytes', side_effect=HTTPError(sync.MANIFEST_URL, 404, 'PRIVATE_TEXT', None, None)):
            result = sync.sync_timestamp_check(self.root, self.sha, live=True)
        self.assertEqual(result['evidence']['reason'], 'PROVIDER_HTTP_404')
        self.assertNotIn('PRIVATE_TEXT', json.dumps(result))

    def test_duplicate_json_keys_and_redirect_urls_rejected(self):
        with self.assertRaises(roster.ContractError):
            sync.strict_json(b'{"schema":1,"schema":2}')
        with self.assertRaises(roster.ContractError):
            sync.public_bytes('https://untrusted.invalid/secret')
        with self.assertRaises(ValueError):
            sync.NoRedirect().redirect_request(None, None, None, None, None, None)

    def test_runtime_success_rechecks_both_providers_and_manifest(self):
        raw = json.dumps(self.manifest).encode()
        metadata = {name: dict(item, id='synthetic_' + name + '_12345') for name, item in self.sources.items()}
        env = {'KVL_AUDIT_DRIVE_MAP': json.dumps({name: {'id': v['id']} for name, v in metadata.items()}),
               'KVL_GOOGLE_ACCESS_TOKEN': 'synthetic-token'}
        def public(url):
            return raw if url == sync.MANIFEST_URL else self.public[url.removeprefix(sync.ORIGIN)]
        def source(file_id, token):
            self.assertEqual(token, 'synthetic-token')
            return next(v for v in metadata.values() if v['id'] == file_id)
        with patch.dict(os.environ, env, clear=True), patch.object(sync, 'public_bytes', side_effect=public) as read, \
                patch.object(sync, 'file_metadata', side_effect=source) as meta, \
                patch.object(sync, 'github_build', return_value=self.build) as build:
            result = sync.sync_timestamp_check(self.root, self.sha, live=True)
        self.assertEqual(result['outcome'], 'PASS')
        self.assertEqual((read.call_count, meta.call_count, build.call_count), (6, 4, 2))

    def test_sync_evidence_rejects_private_payload_even_inside_allowed_fields(self):
        result = check('sync:timestamps', 'NOT VERIFIED')
        result['evidence'] = dict(reason='PRIVATE_TOKEN', pages_created_at='PRIVATE_DATE', published_commit='PRIVATE_SHA',
                                  pages_build_id='PRIVATE_ID', source_count=2, provider={'raw': 'PRIVATE_ROW'})
        safe = safe_check(result)
        self.assertNotIn('PRIVATE', json.dumps(safe))
        self.assertEqual(safe['evidence']['source_count'], 2)

    def test_successful_first_observation_cannot_mask_later_provider_changes(self):
        raw = json.dumps(self.manifest).encode()
        metadata = {name: dict(item, id='synthetic_' + name + '_12345') for name, item in self.sources.items()}
        env = {'KVL_AUDIT_DRIVE_MAP': json.dumps({name: {'id': v['id']} for name, v in metadata.items()}),
               'KVL_GOOGLE_ACCESS_TOKEN': 'synthetic-token'}
        for changed, code in [('build', 'BUILD_CHANGED_DURING_READ'),
                              ('manifest', 'MANIFEST_CHANGED_DURING_READ'),
                              ('source', 'SOURCE_CHANGED_DURING_READ')]:
            calls = dict(manifest=0, source=0)
            def public(url):
                if url != sync.MANIFEST_URL:
                    return self.public[url.removeprefix(sync.ORIGIN)]
                calls['manifest'] += 1
                return raw + (b' ' if changed == 'manifest' and calls['manifest'] > 1 else b'')
            def source(file_id, token):
                calls['source'] += 1
                value = next(v for v in metadata.values() if v['id'] == file_id)
                return dict(value, version='3') if changed == 'source' and calls['source'] > 2 else value
            builds = [self.build, dict(self.build, status='building') if changed == 'build' else self.build]
            with self.subTest(changed=changed), patch.dict(os.environ, env, clear=True), \
                    patch.object(sync, 'public_bytes', side_effect=public), \
                    patch.object(sync, 'file_metadata', side_effect=source), \
                    patch.object(sync, 'github_build', side_effect=builds):
                result = sync.sync_timestamp_check(self.root, self.sha, live=True)
            self.assertEqual(result['outcome'], 'NOT VERIFIED')
            self.assertEqual(result['evidence']['reason'], code)


class ReconstructedIdentityContracts(unittest.TestCase):
    def setUp(self):
        self.payload = dict(schema='KVL_RECONSTRUCTED_IDENTITIES_V1', source_alias='pro-women',
            evidence=[dict(id='SYNTHETIC_SOURCE', kind='ORIGINAL_SHEET',
                reference='https://docs.google.com/spreadsheets/d/SYNTHETIC_SOURCE_ID/edit',
                sha256='a'*64, digest_scope='SOURCE_FILE_BYTES', observed_at='2026-01-01T00:00:00Z')],
            rows=[dict(player_id='KVL-P-000001', name_ko='합성선수1', birth_date='2000-01-02',
                calendar='GREGORIAN', review_status='VERIFIED', evidence_ids=['SYNTHETIC_SOURCE'])])

    def encode(self, payload=None, reseal=True):
        value = deepcopy(payload or self.payload)
        if reseal:
            for item in value['rows']:
                item.pop('identity_sha256', None)
                item['identity_sha256'] = sha256(json.dumps(item, ensure_ascii=False,
                    sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()
        return json.dumps(value, ensure_ascii=False).encode()

    def test_reviewed_exact_identity_and_international_namespace(self):
        result = roster.reconstructed_json(self.encode(), 'pro-women')
        self.assertEqual(result, roster.source_records([row()]))
        self.payload['source_alias'] = 'international'
        self.payload['rows'][0]['player_id'] = 'KVL-I-000001'
        self.assertEqual(roster.reconstructed_json(self.encode(), 'international')['unresolved_rows'], 0)

    def test_pending_and_unknown_calendar_never_become_pass(self):
        for calendar, birth in [('GREGORIAN','2000-01-02'),('LUNAR',''),('UNSPECIFIED','')]:
            self.payload['rows'][0].update(review_status='PENDING', calendar=calendar, birth_date=birth)
            result = roster.reconstructed_json(self.encode(), 'pro-women')
            self.assertEqual(result['unresolved_rows'], 1)
            self.assertIs(result['rows'][0]['reviewed'], False)
            self.assertEqual(roster.compare_identities([dict(row(),source='pro-women')],
                {'pro-women':result})[0], 'NOT VERIFIED')

    def test_verified_calendar_ambiguity_blank_or_screenshot_only_blocks(self):
        for edit in ('lunar','unspecified','blank','screenshot'):
            p=deepcopy(self.payload)
            if edit=='blank': p['rows'][0]['birth_date']=''
            elif edit=='screenshot': p['evidence'][0]['kind']='OWNER_SCREENSHOT'
            else: p['rows'][0]['calendar']=edit.upper()
            with self.subTest(edit=edit), self.assertRaises(roster.ContractError):
                roster.reconstructed_json(self.encode(p),'pro-women')

    def test_mutated_name_or_review_without_new_identity_digest_blocks(self):
        for field,value in [('name_ko','다른선수'),('review_status','PENDING'),('birth_date','2001-01-02')]:
            p=json.loads(self.encode());p['rows'][0][field]=value
            with self.subTest(field=field), self.assertRaisesRegex(roster.ContractError,'RECON_DIGEST'):
                roster.reconstructed_json(self.encode(p,False),'pro-women')

    def test_missing_duplicate_or_extra_evidence_and_private_fields_block(self):
        for edit in ('missing','duplicate','unused','private','schema','kind','time'):
            p=deepcopy(self.payload)
            if edit=='missing':p['rows'][0]['evidence_ids']=['MISSING']
            elif edit=='duplicate':p['evidence']*=2
            elif edit=='unused':p['evidence'].append(dict(p['evidence'][0],id='UNUSED'))
            elif edit=='private':p['rows'][0]['private_notes']='SYNTHETIC_PRIVATE'
            elif edit=='schema':p['schema']='UNKNOWN'
            elif edit=='kind':p['evidence'][0]['kind']='WEBSITE_JSON'
            else:p['evidence'][0]['observed_at']='2099-01-01T00:00:00Z'
            with self.subTest(edit=edit), self.assertRaises(roster.ContractError):
                roster.reconstructed_json(self.encode(p),'pro-women')

    def test_duplicate_rows_json_keys_namespace_and_alias_block(self):
        p=deepcopy(self.payload);p['rows']*=2
        with self.assertRaises(roster.ContractError):roster.reconstructed_json(self.encode(p),'pro-women')
        raw=self.encode().replace(b'"schema":',b'"schema":"DUPLICATE","schema":',1)
        with self.assertRaisesRegex(roster.ContractError,'RECON_DUPLICATE_KEY'):
            roster.reconstructed_json(raw,'pro-women')
        for alias in ('international','common','pro-men'):
            with self.assertRaises(roster.ContractError):roster.reconstructed_json(self.encode(),alias)
        self.payload['rows'][0]['player_id']='KVL-I-000001'
        with self.assertRaisesRegex(roster.ContractError,'SOURCE_NAMESPACE'):
            roster.reconstructed_json(self.encode(),'pro-women')

    def test_repository_or_service_json_cannot_be_independent_evidence(self):
        for host in ('kvolleylab.com','www.kvolleylab.com','github.com','raw.githubusercontent.com','api.github.com'):
            self.payload['evidence'][0]['reference']='https://'+host+'/synthetic.json'
            with self.subTest(host=host), self.assertRaisesRegex(roster.ContractError,'RECON_EVIDENCE'):
                roster.reconstructed_json(self.encode(),'pro-women')

    def test_real_read_path_uses_same_version_check_and_sanitized_hash(self):
        raw=self.encode();file_id='PRIVATE_SYNTHETIC_ID'
        meta=dict(id=file_id,mimeType='application/json',size=str(len(raw)),
            version='1',modifiedTime='2026-01-01T00:00:00Z')
        result=roster.read_source('pro-women',{'id':file_id},'SYNTHETIC_TOKEN',
            fetch=lambda *a,**kw:meta,binary=lambda *a:raw)
        self.assertEqual(result['unresolved_rows'],0)
        public=roster.public_evidence({'source_proofs':{'pro-women':result['proof']}})
        self.assertNotIn('PRIVATE',json.dumps(public))
        self.assertNotIn('합성선수',json.dumps(public,ensure_ascii=False))
        self.assertNotIn('SYNTHETIC_TOKEN',json.dumps(public))
        self.assertEqual(public['source_proofs']['pro-women']['ledger_sha256'],sha256(raw).hexdigest())
        counter=[]
        def moving(*a,**kw):
            counter.append(1)
            return dict(meta,version=str(len(counter)))
        with self.assertRaisesRegex(roster.ContractError,'SOURCE_CHANGED_DURING_READ'):
            roster.read_source('pro-women',{'id':file_id},'SYNTHETIC_TOKEN',fetch=moving,binary=lambda *a:raw)


if __name__ == '__main__':
    unittest.main()
