from copy import deepcopy
import unittest
from scripts import pro_master_tabs as tabs


class MockSheets:
    def __init__(self):
        self.docs = {t['spreadsheet_id']: (g,t) for g,t in tabs.targets().items()}
        self.managed = {}
        self.calls = []
        self.fail = None

    def __call__(self, doc, query=None, batch=None):
        g,t = self.docs[doc]
        if batch:
            if self.fail == g:
                raise RuntimeError('offline')
            self.calls.append(g)
            if len(batch) == 2:
                assert g not in self.managed
                self.managed[g] = {'properties': deepcopy(batch[0]['addSheet']['properties'])}
            update = batch[-1]['updateCells']
            assert update['range']['sheetId'] == tabs.TAB[g] != t['sheet_id']
            assert update['fields'] == 'userEnteredValue'
            self.managed[g]['data'] = [{'rowData': deepcopy(update['rows'])}]
        elif 'ranges' in query:
            assert query['ranges'] == "'공시자동반영'!A1:K500"
            return {'sheets':[self.managed[g]]}
        else:
            sheets = [{'properties':{'sheetId':t['sheet_id'],'title':t['sheet_title']}}]
            if g in self.managed:
                sheets.append(self.managed[g])
            return {'spreadsheetId':doc,'properties':{'title':t['spreadsheet_title']},'sheets':sheets}


class DedicatedTabs(unittest.TestCase):
    def setUp(self):
        self.api = MockSheets()
        row = ['2026-27','구단','6','=plain','S','','','검수','','','']
        self.snapshot = {g:[row.copy(),row.copy()] for g in tabs.TAB}

    def publish(self):
        tabs.sync(self.snapshot,self.api,write=True)

    def test_identical_refresh_departure_and_text(self):
        tabs.sync(self.snapshot,self.api)
        self.assertFalse(self.api.calls)
        self.publish()
        self.publish()
        self.assertEqual(self.api.calls,['M','W'])
        self.snapshot['M'].pop()
        self.publish()
        self.assertEqual(self.api.calls,['M','W','M'])
        data = self.api.managed['M']['data'][0]['rowData']
        self.assertEqual(len(data),3)
        self.assertEqual(data[-1]['values'][3]['userEnteredValue'],{'stringValue':'=plain'})

    def test_edited_second_tab_stops_both(self):
        self.publish()
        self.snapshot['M'].pop()
        cell = self.api.managed['W']['data'][0]['rowData'][2]['values'][2]
        for edit in [{'stringValue':'9'},{'formulaValue':'=6'}]:
            cell['userEnteredValue'] = edit
            with self.assertRaises(ValueError):
                self.publish()
        self.assertEqual(self.api.calls,['M','W'])

    def test_partial_retry(self):
        self.api.fail = 'W'
        with self.assertRaises(RuntimeError):
            self.publish()
        self.api.fail = None
        self.publish()
        self.assertEqual(self.api.calls,['M','W'])

    def test_foreign_tab(self):
        self.api.managed['W'] = {'properties':{'title':tabs.TITLE,'sheetId':44}}
        with self.assertRaises(ValueError):
            self.publish()
        self.assertFalse(self.api.calls)
