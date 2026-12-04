"""Fixed-range, GET-only Drive access must not turn missing evidence into PASS."""
from copy import deepcopy
import json
import os
import unittest
from unittest.mock import patch
from urllib.parse import unquote

from scripts.quality_audit.sources import _drive_input, drive_checks, MASTER_COLUMNS


class DriveTokenAdapter(unittest.TestCase):
    def setUp(self):
        self.mapping = {'cup': {'id': 'syntheticCupId_012345'}}
        self.metadata = {'spreadsheetId': self.mapping['cup']['id'],
                         'sheets': [{'properties': {'title': '경기일정_MASTER'}}]}
        self.payload = {'majorDimension': 'ROWS', 'range': "'경기일정_MASTER'!A1:S600",
                        'values': [MASTER_COLUMNS]}
        self.env = {'KVL_GOOGLE_ACCESS_TOKEN': 'synthetic-token',
                    'KVL_AUDIT_DRIVE_MAP': json.dumps(self.mapping)}

    def fetch(self, url, *, token):
        self.assertEqual(token, 'synthetic-token')
        self.assertTrue(url.startswith('https://sheets.googleapis.com/v4/spreadsheets/syntheticCupId_012345'))
        if '/values/' in url:
            self.assertEqual(unquote(url.split('/values/')[1]), "'경기일정_MASTER'!A1:S600")
            return self.payload
        self.assertEqual(unquote(url.split('?fields=')[1]), 'spreadsheetId,sheets(properties(title))')
        return self.metadata

    def test_existing_short_lived_token_reads_metadata_then_exact_range(self):
        calls = []
        def fetch(url, *, token):
            calls.append(url)
            return self.fetch(url, token=token)
        with patch.dict(os.environ, self.env, clear=True):
            self.assertEqual(_drive_input('cup', self.mapping, fetch=fetch), self.payload)
        self.assertEqual(len(calls), 2)
        self.assertNotIn('/values/', calls[0])
        self.assertIn('/values/', calls[1])

    def test_missing_auth_and_unconfigured_target_do_not_fetch(self):
        with patch.dict(os.environ, {}, clear=True), patch('scripts.quality_audit.sources.get_json') as get:
            self.assertIsNone(_drive_input('cup', self.mapping))
            self.assertIsNone(_drive_input('league', self.mapping))
            get.assert_not_called()

    def test_reject_unbounded_or_ambiguous_mapping_before_fetch(self):
        invalid = [[], {'private': {'id': 'syntheticCupId_012345'}},
                   {'cup': {'id': '../private-notes'}}, {'cup': {'id': 3}},
                   {'cup': {'id': 'syntheticCupId_012345', 'range': 'private!A:Z'}},
                   {'cup': {'id': 'syntheticCupId_012345'}, 'league': {'id': 'syntheticCupId_012345'}}]
        for mapping in invalid:
            with self.subTest(mapping=mapping), patch.dict(os.environ, self.env, clear=True), \
                    patch('scripts.quality_audit.sources.get_json') as get, self.assertRaises(ValueError):
                _drive_input('cup', mapping)
            get.assert_not_called()

    def test_invalid_token_never_enters_request(self):
        for token in ('', 'x\ny', 'x y', 'x\x00y', 'x\x7fy', '한글', 'x' * 8193):
            with self.subTest(token_length=len(token)), patch('scripts.quality_audit.sources.os.environ', {**self.env, 'KVL_GOOGLE_ACCESS_TOKEN': token}), \
                    patch('scripts.quality_audit.sources.get_json') as get, self.assertRaises(ValueError):
                _drive_input('cup', self.mapping)
            get.assert_not_called()

    def test_wrong_workbook_missing_or_duplicate_tab_blocks_range_read(self):
        cases = [{'spreadsheetId': 'other', 'sheets': self.metadata['sheets']},
                 {'spreadsheetId': self.metadata['spreadsheetId'], 'sheets': []},
                 {'spreadsheetId': self.metadata['spreadsheetId'], 'sheets': self.metadata['sheets'] * 2}]
        for metadata in cases:
            with self.subTest(metadata=metadata), patch.dict(os.environ, self.env, clear=True), \
                    patch('scripts.quality_audit.sources.get_json', return_value=metadata) as get, self.assertRaises(ValueError):
                _drive_input('cup', self.mapping)
            self.assertEqual(get.call_count, 1)

    def test_wrong_range_dimension_or_oversized_rows_block(self):
        cases = [{'range': 'private!A1:S600'}, {'range': '경기일정_MASTER!A1:T600'},
                 {'majorDimension': 'COLUMNS'}, {'values': [[]] * 601},
                 {'values': [[None] * 20]}, {'values': [42]}]
        for change in cases:
            payload = {**deepcopy(self.payload), **change}
            with self.subTest(change=list(change)), patch.dict(os.environ, self.env, clear=True), \
                    patch('scripts.quality_audit.sources.get_json', side_effect=[self.metadata, payload]), self.assertRaises(ValueError):
                _drive_input('cup', self.mapping)

    def test_transport_exception_is_sanitized_and_never_passes(self):
        with patch.dict(os.environ, self.env, clear=True), \
                patch('scripts.quality_audit.sources.get_json', side_effect=ConnectionError('synthetic-token private notes')):
            rows = drive_checks([])
        self.assertEqual([r['outcome'] for r in rows], ['NOT VERIFIED', 'NOT VERIFIED'])
        serialized = json.dumps(rows)
        self.assertNotIn('synthetic-token', serialized)
        self.assertNotIn('private notes', serialized)
        self.assertNotIn('syntheticCupId', serialized)

    def test_data_difference_remains_failure_after_successful_auth(self):
        row = ['M1', 'kovo-cup-2026', '남자', 'A', '조별리그', '2026-10-20', '', '14:00',
               'Home', 'Away', '', '', '종료', '3', '0', '25-20 25-20 25-20']
        from scripts.quality_audit.sources import master_rows
        local = master_rows([MASTER_COLUMNS, row])
        self.payload['values'].append(row[:5] + ['2026-10-21'] + row[6:])
        with patch.dict(os.environ, self.env, clear=True), patch('scripts.quality_audit.sources.get_json', side_effect=self.fetch):
            result = drive_checks(local)
        self.assertEqual(result[0]['outcome'], 'FAIL')
        self.assertEqual(result[1]['outcome'], 'NOT VERIFIED')
        self.assertNotIn('synthetic-token', json.dumps(result))


if __name__ == '__main__':
    unittest.main()
