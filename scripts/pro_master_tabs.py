"""Publish a validated current-season snapshot exclusively to two owned tabs."""
import hashlib
import json
import os
from pathlib import Path
import sys
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
TARGET_HASH = '0e429f3a7c2defe11f31018f21736e43c3d9a6a90d92eb7907b63400c4dc85fe'
TITLE = '공시자동반영'
HEADER = ['시즌','구단','등번호','선수명','포지션','생년월일','Player_ID','연결상태','등록공시','최근공시','개인 프로필']
GRID = {'rowCount': 500, 'columnCount': len(HEADER), 'frozenRowCount': 2}
TAB = {'M': 710020171, 'W': 710030171}


def check(ok):
    if not ok:
        raise ValueError('Refusing unexpected source or edited sheet')


def targets():
    raw = (ROOT / 'data/player-updates/master_targets.json').read_bytes()
    check(hashlib.sha256(raw).hexdigest() == TARGET_HASH)
    result = json.loads(raw)['targets']
    check([r['gender'] for r in result] == ['남', '여'])
    return dict(zip(TAB, result))


def matrix(gender, rows):
    check(0 < len(rows) <= GRID['rowCount'] - 2)
    for row in rows:
        check(len(row) == len(HEADER) and row[0] == '2026-27' and row[1] and row[3])
        check(all(isinstance(s, str) and len(s) < 400 for s in row))
    digest = hashlib.sha256(json.dumps(rows, separators=(',', ':')).encode()).hexdigest()
    return [['KVL 자동 갱신 v1 ' + gender + ' / 수기 수정 금지', digest], HEADER, *rows]


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def google(doc, query=None, batch=None):
    url = 'https://sheets.googleapis.com/v4/spreadsheets/' + doc
    data = None
    if batch is None:
        url += '?' + urlencode(query)
    else:
        url += ':batchUpdate'
        data = json.dumps({'requests': batch}).encode()
    req = Request(url, data=data, headers={
        'Authorization': 'Bearer ' + os.environ['SHEETS_ACCESS_TOKEN'],
        'Content-Type': 'application/json'})
    with build_opener(NoRedirect).open(req, timeout=30) as response:
        return json.load(response)


def inspect(api, target, gender):
    doc = target['spreadsheet_id']
    meta = api(doc, query={'fields': 'spreadsheetId,properties(title),sheets(properties,protectedRanges,merges)'})
    check(meta['spreadsheetId'] == doc and meta['properties']['title'] == target['spreadsheet_title'])
    props = [s['properties'] for s in meta['sheets']]
    check(any(p.get('sheetId') == target['sheet_id'] and p['title'] == target['sheet_title'] for p in props))
    matches = [p for p in props if p['title'] == TITLE or p.get('sheetId') == TAB[gender]]
    if not matches:
        return None
    p, = matches
    managed, = [s for s in meta['sheets'] if s['properties'] == p]
    check(not managed.get('protectedRanges') and not managed.get('merges'))
    check(p['title'] == TITLE and p.get('sheetId') == TAB[gender])
    check(all(p['gridProperties'].get(k) == v for k, v in GRID.items()))
    tab, = api(doc, query={'ranges': "'공시자동반영'!A1:K500",
        'fields': 'sheets(properties(sheetId,title),data(rowData(values(userEnteredValue,note,dataValidation))))'})['sheets']
    check(tab['properties']['sheetId'] == TAB[gender] and tab['properties']['title'] == TITLE)
    grid, = tab['data']
    values = []
    for record in grid.get('rowData', []):
        row = []
        for cell in record.get('values', []):
            val = cell.get('userEnteredValue', {})
            check(not cell.get('note') and not cell.get('dataValidation') and (not val or set(val) == {'stringValue'}))
            row.append(val.get('stringValue', ''))
        width = len(HEADER) if values else 2
        check(not any(row[width:]))
        values.append((row + [''] * width)[:width])
    check(values == matrix(gender, values[2:]))
    return values


def requests_for(gender, values, create):
    sid = TAB[gender]
    requests = []
    if create:
        requests.append({'addSheet': {'properties': {'sheetId': sid, 'title': TITLE, 'gridProperties': GRID}}})
    # A bounded range clears surplus values after departures in this tab alone.
    requests.append({'updateCells': {
        'range': {'sheetId': sid, 'startRowIndex': 0, 'endRowIndex': GRID['rowCount'],
                  'startColumnIndex': 0, 'endColumnIndex': len(HEADER)},
        'fields': 'userEnteredValue',
        'rows': [{'values': [{'userEnteredValue': {'stringValue': s}} if s else {} for s in row]}
                 for row in values]}})
    return requests


def sync(snapshot, api=google, write=False):
    docs = targets()
    desired = {g: matrix(g, snapshot[g]) for g in docs}
    old = {g: inspect(api, t, g) for g, t in docs.items()}
    for g, target in docs.items():
        if old[g] == desired[g]:
            print(g, 'unchanged')
            continue
        if not write:
            print(g, 'would create' if old[g] is None else 'would refresh')
            continue
        check(inspect(api, target, g) == old[g])
        api(target['spreadsheet_id'], batch=requests_for(g, desired[g], old[g] is None))
        check(inspect(api, target, g) == desired[g])
        print(g, 'verified', len(snapshot[g]))


if __name__ == '__main__':
    try:
        snapshot = json.load(sys.stdin)
        for gender in TAB:
            matrix(gender, snapshot[gender])
            print(gender, len(snapshot[gender]), 'linked', sum(bool(r[6]) for r in snapshot[gender]))
        if sys.argv[1:] in (['--write'], ['--preflight']):
            check(os.getenv('GITHUB_REPOSITORY') == 'kvolleylab/kvolleylab' and
                  os.getenv('GITHUB_REF') == 'refs/heads/main' and os.getenv('KVL_PRO_MASTER_SYNC_ENABLED') == ('true' if sys.argv[1] == '--write' else 'preflight'))
            sync(snapshot, write=sys.argv[1] == '--write')
        else:
            check(len(sys.argv) == 1)
    except Exception as exc:
        sys.exit('Current master sync stopped: ' + type(exc).__name__ + ' ' + str(getattr(exc, 'code', '')))
