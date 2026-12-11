"""Read-only, bounded identity census of every current player-catalog input.

No name-based joining, reviewed overlay, source mutation or raw-row logging.
The comparison covers ID, Korean name and DOB. Team/competition snapshots and
historical affiliation checks remain separate required checks, not substitutes.
"""
from collections import Counter
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from io import BytesIO
import base64
import gzip
import json
import os
from pathlib import Path, PurePosixPath
import re
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlparse
from urllib.request import Request, build_opener
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from .core import check, now_kst
from .sources import NoRedirect, get_json

SOURCES = ('common', 'pro-men', 'pro-women', 'international', 'national')
NATIONAL_RANGE = "'Player_ID_매칭'!A4:D1000"
INPUTS = (
    'data/master/player_master_229_v2.json',
    'data/master/player_master_school_v1.json',
    'data/master/player_master_international_v1.json',
    'data/master/player_master_pro_vleague_2026_27_v1.json',
    'data/national/player_id_links_v1.json',
    'data/domestic/university-u-league-women-2026.json',
    'data/domestic/university-danyang-women-2026.json',
    'data/master/school_v2/meta.json',
)
IDENTITY_HEADER = ['구분', '구단', '등번호', '이름', '생년월일', '포지션', '이전 ID',
                   '확정 ID', '검수결과', '동명이인 구분', '공시 출처']
PRO_REVIEWED = frozenset(('확정', '추가 출처로 생년월일 확정 → 기존 KVL ID 정확 매칭',
                          '생년월일 일치 · ID 확정 반영',
                          '기존 Player_ID DB 성명·생년월일 일치 · 공시 구단 대조'))
RANGE = "'선수ID_신원검수'!A3:K300"
MAX_BYTES = 8_000_000
READ_STAGES = ('METADATA', 'DOWNLOAD', 'SHEET_INFO', 'SHEET_VALUES', 'REVISION')
READ_ERRORS = ('HTTP_401', 'HTTP_403', 'HTTP_404', 'HTTP_429', 'HTTP_OTHER',
               'SERVICE_DISABLED', 'NETWORK', 'INVALID_RESPONSE')
REASONS = frozenset(('DOB_TYPE DOB_FORMAT DOB_RANGE PLAYER_ID PLAYER_NAME INPUT_SIZE SCHOOL_PARTS '
    'SCHOOL_PATH SCHOOL_SIZE SCHOOL_EXPANSION SCHOOL_COUNT PRO_GENDER LOCAL_DUPLICATE_OR_EMPTY '
    'XML_ENTITY XLSX_SIZE XLSX_ARCHIVE XLSX_DATE_SYSTEM XLSX_TAB XLSX_RELATION XLSX_PART '
    'XLSX_ROW_BOUND XLSX_CELL IDENTITY_FORMULA XLSX_STRING XLSX_BIRTH_SERIAL XLSX_HEADER '
    'SOURCE_DUPLICATE_OR_EMPTY PRO_RANGE PRO_SCHEMA_OR_BOUND SOURCE_MAPPING ACCESS_TOKEN '
    'SOURCE_METADATA SOURCE_ID SOURCE_RESPONSE SOURCE_SIZE SOURCE_ALIAS SOURCE_MIME SOURCE_LENGTH '
    'PRO_TAB_BOUND NATIONAL_TAB_BOUND NATIONAL_SCHEMA SOURCE_CHANGED_DURING_READ SOURCE_UNRESOLVED SOURCE_ACCESS_OR_SCHEMA '
    'LOCAL_OR_SOURCE_CONTRACT CATALOG_INPUT_SCOPE SOURCE_NAMESPACE NOT_CONFIGURED_OR_NOT_READ READ_AND_VERSION_CHECKED '
    'RECON_SCHEMA RECON_DUPLICATE_KEY RECON_ALIAS RECON_EVIDENCE RECON_ROW RECON_REVIEW '
    'RECON_CALENDAR RECON_DIGEST RECON_SOURCE_BINDING').split())
REASONS |= {f'{stage}_{error}' for stage in READ_STAGES for error in READ_ERRORS}
NS = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main',
      'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}


class ContractError(ValueError):
    """Only fixed reason codes, never untrusted source values."""


def require(value, code):
    if not value:
        raise ContractError(code)


def dob(value):
    if value in (None, ''):
        return ''
    require(isinstance(value, str), 'DOB_TYPE')
    # The common workbook contains reviewed ISO dates serialized at midnight.
    value = re.sub(r' 00:00:00$', '', value)
    require(re.fullmatch(r'\d{4}-\d{2}-\d{2}', value), 'DOB_FORMAT')
    parsed = date.fromisoformat(value)
    require(1900 <= parsed.year <= date.today().year, 'DOB_RANGE')
    return value


def identity(pid, name, birth, *, reviewed=True):
    require(isinstance(pid, str) and re.fullmatch(r'KVL-[PI]-\d{6}', pid), 'PLAYER_ID')
    require(isinstance(name, str) and bool(name.strip()) and name == name.strip()
            and len(name) <= 150, 'PLAYER_NAME')
    return dict(id=pid, name=name, dob=dob(birth), reviewed=reviewed is True)


def _json(path):
    raw = Path(path).read_bytes()
    require(len(raw) <= MAX_BYTES, 'INPUT_SIZE')
    return json.loads(raw)


def local_census(root):
    """Keep every occurrence; never conceal raw conflicts by merging a catalog."""
    root, rows, counts = Path(root), [], {}
    declared = set()
    for loader in ('assets/js/player-search-v2.js', 'assets/js/player-school-master-v2.js'):
        declared.update(re.findall(r'data/[A-Za-z0-9_/.-]+\.json', (root / loader).read_text()))
    require(declared == set(INPUTS), 'CATALOG_INPUT_SCOPE')
    for path in INPUTS:
        value = _json(root / path)
        if path.endswith('/meta.json'):
            files = value['files']
            require(isinstance(files, list) and 0 < len(files) <= 32
                    and len(files) == len(set(files)), 'SCHOOL_PARTS')
            parts = []
            for part in files:
                require(isinstance(part, str) and part.startswith('data/master/school_v2/')
                        and '..' not in PurePosixPath(part).parts
                        and (root / part).resolve().is_relative_to(root.resolve()), 'SCHOOL_PATH')
                parts.append((root / part).read_bytes())
            require(sum(map(len, parts)) <= MAX_BYTES, 'SCHOOL_SIZE')
            with gzip.GzipFile(fileobj=BytesIO(base64.b64decode(b''.join(parts)))) as stream:
                raw = stream.read(MAX_BYTES + 1)
            require(len(raw) <= MAX_BYTES, 'SCHOOL_EXPANSION')
            data = json.loads(raw)
            require(isinstance(data, list) and len(data) == value['count'], 'SCHOOL_COUNT')
            data = [identity(r[0], r[1], r[5]) for r in data]
        elif path.startswith('data/domestic/'):
            data = [identity(r['id'], r['name'], r.get('dob')) for r in value['players']]
        elif path.startswith('data/national/'):
            data = [dict(identity(r['player_id'], r['name_ko'], r.get('birth_date')), source='national')
                    for r in value['links']]
        else:
            data = []
            for raw in value:
                r = identity(raw['system']['player_id'], raw['identity']['name_ko'], raw['identity'].get('birth_date'))
                if 'international_v1' in path:
                    # Existing compat loader gives legacy international IDs a
                    # KVL-I namespace. Never join them to domestic KVL-P rows.
                    r.update(id='KVL-I-' + r['id'].rsplit('-', 1)[1], source='international')
                if 'pro_vleague' in path:
                    gender = raw['identity']['gender']
                    require(gender in ('M', 'W', 'F'), 'PRO_GENDER')
                    r['source'] = 'pro-men' if gender == 'M' else 'pro-women'
                data.append(r)
        require(data and len({r['id'] for r in data}) == len(data), 'LOCAL_DUPLICATE_OR_EMPTY')
        counts[path] = len(data)
        rows.extend(dict(r, source=r.get('source', 'common')) for r in data)
    return rows, counts


def _xml(raw):
    require(b'<!DOCTYPE' not in raw.upper() and b'<!ENTITY' not in raw.upper(), 'XML_ENTITY')
    return ET.fromstring(raw)


def common_xlsx(raw, *, namespace='P'):
    """Parse only the known common MASTER's identity columns, without macros."""
    require(isinstance(raw, bytes) and len(raw) <= MAX_BYTES, 'XLSX_SIZE')
    with ZipFile(BytesIO(raw)) as archive:
        info = archive.infolist()
        require(len(info) <= 200 and len({i.filename for i in info}) == len(info)
                and sum(i.file_size for i in info) <= 32_000_000
                and all(i.file_size <= MAX_BYTES and not i.flag_bits & 1 for i in info), 'XLSX_ARCHIVE')
        workbook = _xml(archive.read('xl/workbook.xml'))
        props = workbook.find('m:workbookPr', NS)
        require(props is None or props.get('date1904') in (None, '0', 'false'), 'XLSX_DATE_SYSTEM')
        tabs = [s for s in workbook.findall('m:sheets/m:sheet', NS) if s.get('name') == '선수마스터']
        require(len(tabs) == 1, 'XLSX_TAB')
        rels = _xml(archive.read('xl/_rels/workbook.xml.rels'))
        links = [r for r in rels if r.get('Id') == tabs[0].get('{' + NS['r'] + '}id')]
        require(len(links) == 1 and links[0].get('TargetMode') != 'External', 'XLSX_RELATION')
        target = links[0].get('Target', '')
        part = target.lstrip('/') if target.startswith('/xl/') else 'xl/' + target
        require(part.startswith('xl/worksheets/') and '..' not in PurePosixPath(part).parts, 'XLSX_PART')
        strings = []
        if 'xl/sharedStrings.xml' in archive.namelist():
            strings = [''.join(t.text or '' for t in s.iter('{' + NS['m'] + '}t'))
                       for s in _xml(archive.read('xl/sharedStrings.xml'))]
        sheet = _xml(archive.read(part))
        extracted, seen_rows = {}, set()
        for row in sheet.findall('m:sheetData/m:row', NS):
            index = int(row.get('r'))
            require(1 <= index <= 5000 and index not in seen_rows, 'XLSX_ROW_BOUND')
            seen_rows.add(index)
            cells, seen_cells = {}, set()
            for cell in row.findall('m:c', NS):
                address = cell.get('r', '')
                match = re.fullmatch(r'([A-Z]+)(\d+)', address)
                require(match and int(match[2]) == index and address not in seen_cells, 'XLSX_CELL')
                seen_cells.add(address)
                column = match[1]
                if column not in ('A', 'C', 'G', 'P'):
                    continue
                require(cell.find('m:f', NS) is None, 'IDENTITY_FORMULA')
                node = cell.find('m:v', NS)
                text = node.text if node is not None else ''
                if cell.get('t') == 's':
                    require(text and text.isdigit() and int(text) < len(strings), 'XLSX_STRING')
                    text = strings[int(text)]
                elif cell.get('t') == 'inlineStr':
                    text = ''.join(t.text or '' for t in cell.findall('m:is//m:t', NS))
                elif column == 'G' and index > 4 and text and cell.get('t') in (None, 'n'):
                    number = float(text)
                    require(number.is_integer() and 60 < number < 100000, 'XLSX_BIRTH_SERIAL')
                    text = (date(1899, 12, 30) + timedelta(days=int(number))).isoformat()
                cells[column] = text or ''
            extracted[index] = cells
        require(extracted.get(4) == dict(A='선수ID', C='한글명', G='생년월일', P='검수상태'), 'XLSX_HEADER')
        rows, missing = [], 0
        for index, cells in extracted.items():
            if index <= 4 or not any(cells.values()):
                continue
            if not cells.get('A'):
                missing += 1
                continue
            rows.append(identity(cells['A'], cells.get('C'), cells.get('G'), reviewed=cells.get('P') == '확정'))
        require(namespace in ('P', 'I') and all(r['id'].startswith('KVL-' + namespace + '-') for r in rows), 'SOURCE_NAMESPACE')
        return source_records(rows, missing=missing)


def source_records(rows, *, missing=0):
    require(type(missing) is int and 0 <= missing <= 5000, 'SOURCE_UNRESOLVED')
    # An authenticated sheet with all IDs pending is evidence of unresolved
    # rows, not an empty input and never a PASS. Preserve the diagnostic count.
    require((rows or missing) and len(rows) <= 5000 and len({r['id'] for r in rows}) == len(rows), 'SOURCE_DUPLICATE_OR_EMPTY')
    return dict(rows=rows, unresolved_rows=missing + sum(not r['reviewed'] or not r['dob'] for r in rows))


def reconstructed_json(raw, alias):
    """Read a separate reviewed identity ledger; never promote the candidate XLSX.

    This has the same trust boundary as an owner-controlled reviewed MASTER.
    Source references and hashes preserve provenance, not source authority by
    themselves. PENDING rows (including an unspecified birth calendar) remain
    unresolved, even when their proposed ID and name match the public catalog.
    This parser performs no fetches to URLs stored in the private ledger.
    """
    require(isinstance(raw, bytes) and len(raw) <= MAX_BYTES, 'SOURCE_SIZE')
    def unique(pairs):
        require(len({key for key, _ in pairs}) == len(pairs), 'RECON_DUPLICATE_KEY')
        return dict(pairs)
    data = json.loads(raw, object_pairs_hook=unique)
    require(isinstance(data, dict) and set(data) == {
        'schema', 'source_alias', 'evidence', 'rows'}, 'RECON_SCHEMA')
    require(data['schema'] == 'KVL_RECONSTRUCTED_IDENTITIES_V1', 'RECON_SCHEMA')
    require(alias in ('pro-women', 'international') and data['source_alias'] == alias, 'RECON_ALIAS')
    evidence = data['evidence']
    require(isinstance(evidence, list) and 0 < len(evidence) <= 1000, 'RECON_EVIDENCE')
    by_id = {}
    for item in evidence:
        require(isinstance(item, dict) and set(item) == {
            'id', 'kind', 'reference', 'sha256', 'digest_scope', 'observed_at'}, 'RECON_EVIDENCE')
        eid = item['id']
        require(isinstance(eid, str) and re.fullmatch(r'[A-Z0-9_-]{1,80}', eid)
                and eid not in by_id, 'RECON_EVIDENCE')
        require(item['kind'] in ('ORIGINAL_SHEET', 'SOURCE_ARCHIVE', 'OFFICIAL_PROFILE',
                                 'OWNER_SCREENSHOT'), 'RECON_EVIDENCE')
        require(item['digest_scope'] in ('SOURCE_FILE_BYTES', 'EXTRACTED_IDENTITY_FACTS',
                                        'OWNER_SCREENSHOT_BYTES'), 'RECON_EVIDENCE')
        ref = item['reference']
        require(isinstance(ref, str) and 0 < len(ref) <= 500
                and not any(ord(c) < 32 for c in ref), 'RECON_EVIDENCE')
        # No public JSON or repository checkout may masquerade as an
        # independent primary source. Private references are never emitted.
        parsed = urlparse(ref)
        require(parsed.scheme == 'https' and parsed.hostname
                and not parsed.username and not parsed.password and not parsed.fragment
                and parsed.hostname.lower() not in {'kvolleylab.com', 'www.kvolleylab.com',
                    'github.com', 'raw.githubusercontent.com', 'api.github.com'}, 'RECON_EVIDENCE')
        require(isinstance(item['sha256'], str) and re.fullmatch(r'[a-f0-9]{64}', item['sha256']), 'RECON_DIGEST')
        stamp = item['observed_at']
        require(isinstance(stamp, str) and re.fullmatch(
            r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})', stamp), 'RECON_EVIDENCE')
        require(datetime.fromisoformat(stamp.replace('Z', '+00:00')) <=
                datetime.now(timezone.utc) + timedelta(seconds=60), 'RECON_EVIDENCE')
        by_id[eid] = item
    raw_rows, rows, used = data['rows'], [], set()
    require(isinstance(raw_rows, list) and 0 < len(raw_rows) <= 5000, 'RECON_ROW')
    for item in raw_rows:
        require(isinstance(item, dict) and set(item) == {
            'player_id', 'name_ko', 'birth_date', 'calendar', 'review_status',
            'evidence_ids', 'identity_sha256'}, 'RECON_ROW')
        require(item['review_status'] in ('VERIFIED', 'PENDING'), 'RECON_REVIEW')
        require(item['calendar'] in ('GREGORIAN', 'LUNAR', 'UNSPECIFIED'), 'RECON_CALENDAR')
        refs = item['evidence_ids']
        require(isinstance(refs, list) and 0 < len(refs) <= 10
                and all(isinstance(x, str) and x in by_id for x in refs)
                and len(set(refs)) == len(refs), 'RECON_SOURCE_BINDING')
        bound = {key: value for key, value in item.items() if key != 'identity_sha256'}
        require(item['identity_sha256'] == sha256(json.dumps(bound, ensure_ascii=False,
                sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest(), 'RECON_DIGEST')
        verified = item['review_status'] == 'VERIFIED'
        require(not verified or (item['calendar'] == 'GREGORIAN' and item['birth_date']
                and any(by_id[eid]['kind'] != 'OWNER_SCREENSHOT' for eid in refs)), 'RECON_REVIEW')
        namespace = 'I' if alias == 'international' else 'P'
        record = identity(item['player_id'], item['name_ko'], item['birth_date'], reviewed=verified)
        require(record['id'].startswith('KVL-' + namespace + '-'), 'SOURCE_NAMESPACE')
        require(item['calendar'] == 'GREGORIAN' or not record['dob'], 'RECON_CALENDAR')
        used.update(refs)
        rows.append(record)
    require(used == set(by_id), 'RECON_SOURCE_BINDING')
    return source_records(rows)


def national_sheet(payload):
    require(isinstance(payload, dict) and payload.get('majorDimension') == 'ROWS'
            and payload.get('range') in (NATIONAL_RANGE, NATIONAL_RANGE.replace("'", '')),
            'NATIONAL_SCHEMA')
    values = payload.get('values')
    require(isinstance(values, list) and 1 < len(values) <= 997
            and values[0] == ['상태', 'Player ID', '선수명', '생년월일'], 'NATIONAL_SCHEMA')
    rows, missing = [], 0
    for cells in values[1:]:
        require(isinstance(cells, list) and len(cells) <= 4, 'NATIONAL_SCHEMA')
        if not any(cells):
            continue
        status, pid, name, birth = cells + [''] * (4 - len(cells))
        if not pid:
            missing += 1
            continue
        record = identity(pid, name, birth, reviewed=status == '연결완료')
        require(pid.startswith('KVL-P-'), 'SOURCE_NAMESPACE')
        rows.append(record)
    return source_records(rows, missing=missing)


def pro_sheet(payload):
    require(isinstance(payload, dict) and payload.get('range') in (RANGE, RANGE.replace("'", ''))
            and payload.get('majorDimension') == 'ROWS', 'PRO_RANGE')
    values = payload.get('values')
    require(isinstance(values, list) and 1 < len(values) < 298
            and values[0] == IDENTITY_HEADER
            and all(isinstance(r, list) and len(r) <= 11 for r in values), 'PRO_SCHEMA_OR_BOUND')
    rows, missing = [], 0
    for value in values[1:]:
        if not any(value):
            continue
        r = value + [''] * (11 - len(value))
        if not isinstance(r[7], str) or not re.fullmatch(r'KVL-P-\d{6}', r[7]):
            missing += 1
            continue
        reviewed = isinstance(r[8], str) and (r[8] in PRO_REVIEWED or r[8] == (
            '대한배구협회 2022 AVC컵 / VolleyballWorld 2026 동일 DOB ' + str(r[4])
            + ' · 내부 Player_ID 성명+DOB 일치 복구'))
        birth = r[4]
        # Observed FORMATTED_VALUE contract of this exact native worksheet.
        # YYYY.MM.DD has no locale/day-month ambiguity; other forms still fail.
        if isinstance(birth, str) and re.fullmatch(r'\d{4}\.\d{2}\.\d{2}', birth):
            birth = birth.replace('.', '-')
        rows.append(identity(r[7], r[3], birth, reviewed=reviewed))
    return source_records(rows, missing=missing)


def mapping_from_env(name, allowed):
    # GitHub expands an unavailable secret to an empty string. Treat that as
    # unconfigured, so the full local census and missing-source evidence survive.
    # Malformed/nonempty configuration must still fail closed without echoing it.
    raw = os.environ.get(name, '')
    require(len(raw) <= 8192, 'SOURCE_MAPPING')
    def unique_object(pairs):
        require(len({key for key, _ in pairs}) == len(pairs), 'SOURCE_MAPPING')
        return dict(pairs)
    try:
        mapping = json.loads(raw, object_pairs_hook=unique_object) if raw else {}
    except (ValueError, TypeError):
        raise ContractError('SOURCE_MAPPING') from None
    require(isinstance(mapping, dict) and set(mapping) <= set(allowed)
            and all(isinstance(v, dict) and set(v) == {'id'} and isinstance(v['id'], str)
                    and re.fullmatch(r'[A-Za-z0-9_-]{10,200}', v['id']) for v in mapping.values())
            and len({v['id'] for v in mapping.values()}) == len(mapping), 'SOURCE_MAPPING')
    return mapping


def access_token():
    token = os.environ.get('KVL_GOOGLE_ACCESS_TOKEN')
    if token is None and os.environ.get('GOOGLE_APPLICATION_CREDENTIALS'):
        import google.auth
        from google.auth.transport.requests import Request as AuthRequest
        credentials, _ = google.auth.default(scopes=['https://www.googleapis.com/auth/drive.readonly',
                                                    'https://www.googleapis.com/auth/spreadsheets.readonly'])
        credentials.refresh(AuthRequest())
        token = credentials.token
    if token is not None:
        require(isinstance(token, str) and 0 < len(token) <= 8192
                and all(33 <= ord(c) <= 126 for c in token), 'ACCESS_TOKEN')
    return token


@contextmanager
def source_read(stage):
    """Keep the failed operation and a fixed reason, never the URL or response text."""
    try:
        yield
    except ContractError:
        raise
    except HTTPError as exc:
        reason = f'HTTP_{exc.code}' if exc.code in (401, 403, 404, 429) else 'HTTP_OTHER'
        try:
            if exc.code == 403:
                error = json.loads(exc.read(16384)).get('error', {})
                if any(isinstance(item, dict) and item.get('reason') == 'SERVICE_DISABLED'
                       for item in error.get('details', [])):
                    reason = 'SERVICE_DISABLED'
        except (AttributeError, TypeError, ValueError, OSError):
            pass
        finally:
            exc.close()
        raise ContractError(f'{stage}_{reason}') from None
    except (URLError, OSError):
        raise ContractError(f'{stage}_NETWORK') from None
    except (ValueError, KeyError, TypeError, AttributeError):
        raise ContractError(f'{stage}_INVALID_RESPONSE') from None


def file_metadata(file_id, token, fetch=get_json):
    fields = quote('id,mimeType,size,version,modifiedTime,md5Checksum', safe='')
    result = fetch('https://www.googleapis.com/drive/v3/files/' + file_id + '?fields=' + fields, token=token)
    require(isinstance(result, dict) and result.get('id') == file_id
            and isinstance(result.get('version'), str) and re.fullmatch(r'[1-9][0-9]{0,29}', result['version'])
            and isinstance(result.get('modifiedTime'), str)
            and re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})', result['modifiedTime']), 'SOURCE_METADATA')
    try:
        stamp = datetime.fromisoformat(result['modifiedTime'].replace('Z', '+00:00'))
    except ValueError as exc:
        raise ContractError('SOURCE_METADATA') from exc
    require(stamp <= datetime.now(timezone.utc) + timedelta(seconds=60), 'SOURCE_METADATA')
    return result


def get_xlsx(file_id, token):
    require(re.fullmatch(r'[A-Za-z0-9_-]{10,200}', file_id), 'SOURCE_ID')
    url = 'https://www.googleapis.com/drive/v3/files/' + file_id + '?alt=media'
    request = Request(url, method='GET', headers={'Authorization': 'Bearer ' + token,
                                                'User-Agent': 'KVL-Quality-Audit/2'})
    with build_opener(NoRedirect).open(request, timeout=20) as response:
        require(response.status == 200 and response.geturl() == url, 'SOURCE_RESPONSE')
        body = response.read(MAX_BYTES + 1)
    require(len(body) <= MAX_BYTES, 'SOURCE_SIZE')
    return body


def read_source(alias, entry, token, *, fetch=get_json, binary=get_xlsx):
    require(alias in SOURCES, 'SOURCE_ALIAS')
    file_id = entry['id']
    with source_read('METADATA'):
        before = file_metadata(file_id, token, fetch)
    if before.get('mimeType') == 'application/json':
        with source_read('DOWNLOAD'):
            raw = binary(file_id, token)
        require(str(len(raw)) == before.get('size'), 'SOURCE_LENGTH')
        result = reconstructed_json(raw, alias)
    elif alias in ('common', 'international'):
        require(before.get('mimeType') == 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'SOURCE_MIME')
        with source_read('DOWNLOAD'):
            raw = binary(file_id, token)
        require(str(len(raw)) == before.get('size'), 'SOURCE_LENGTH')
        result = common_xlsx(raw, namespace='I' if alias == 'international' else 'P')
    else:
        require(before.get('mimeType') == 'application/vnd.google-apps.spreadsheet', 'SOURCE_MIME')
        base = 'https://sheets.googleapis.com/v4/spreadsheets/' + file_id
        with source_read('SHEET_INFO'):
            meta = fetch(base + '?fields=' + quote('spreadsheetId,sheets(properties(title,gridProperties(rowCount)))', safe=''), token=token)
            national = alias == 'national'
            title, first, last, rng, parse = (('Player_ID_매칭', 4, 1000, NATIONAL_RANGE, national_sheet)
                                             if national else ('선수ID_신원검수', 3, 300, RANGE, pro_sheet))
            tabs = [s['properties'] for s in meta['sheets'] if s['properties'].get('title') == title]
            require(meta['spreadsheetId'] == file_id and len(tabs) == 1
                    and first < tabs[0]['gridProperties']['rowCount'] <= last,
                    'NATIONAL_TAB_BOUND' if national else 'PRO_TAB_BOUND')
        with source_read('SHEET_VALUES'):
            result = parse(fetch(base + '/values/' + quote(rng, safe='') + '?valueRenderOption=FORMATTED_VALUE', token=token))
    with source_read('REVISION'):
        require(before == file_metadata(file_id, token, fetch), 'SOURCE_CHANGED_DURING_READ')
    # Hash whole normalized evidence, never single private identifiers or rows.
    result['proof'] = dict(normalized_sha256=sha256(json.dumps(result, sort_keys=True, ensure_ascii=False).encode()).hexdigest(),
                           version=before['version'], modified_at=before['modifiedTime'], observed_at=now_kst())
    if before.get('mimeType') == 'application/json':
        # Bind evidence references, review states and their digests as well as
        # the normalized identity rows. This is not a signature or approval.
        result['proof']['ledger_sha256'] = sha256(raw).hexdigest()
    return result


def compare_identities(local, sources):
    """Exact ID join only; a known mismatch fails even with incomplete sources."""
    counts = Counter(total=len(local), matched=0, missing=0, conflicts=0, unknown_dob=0,
                     unreviewed=0, source_rows=0, source_unresolved=0)
    indices = {}
    for alias, source in sources.items():
        require(alias in SOURCES, 'SOURCE_ALIAS')
        require(type(source['unresolved_rows']) is int and source['unresolved_rows'] >= 0, 'SOURCE_UNRESOLVED')
        validated = source_records(source['rows'], missing=1 if not source['rows'] and source['unresolved_rows'] else 0)
        require(type(source['unresolved_rows']) is int and source['unresolved_rows'] >= validated['unresolved_rows'], 'SOURCE_UNRESOLVED')
        counts['source_rows'] += len(source['rows'])
        counts['source_unresolved'] += source['unresolved_rows']
        indices[alias] = {r['id']: r for r in source['rows']}
    for local_row in local:
        source = indices.get(local_row['source'], {}).get(local_row['id'])
        # A national link must agree with the common MASTER wherever both have this ID.
        # Professional/school occurrences never borrow evidence from the national sheet.
        applicable = [source] if source else []
        if local_row['source'] == 'national':
            common = indices.get('common', {}).get(local_row['id'])
            if common:
                applicable.append(common)
        if any(r['name'] != local_row['name'] or
               (r['dob'] and local_row['dob'] and r['dob'] != local_row['dob']) for r in applicable):
            counts['conflicts'] += 1
        elif source is None:
            counts['missing'] += 1
        elif not local_row['dob'] or any(not r['dob'] for r in applicable):
            counts['unknown_dob'] += 1
        elif any(not r['reviewed'] for r in applicable):
            counts['unreviewed'] += 1
        else:
            counts['matched'] += 1
    outcome = ('FAIL' if counts['conflicts'] else 'NOT VERIFIED'
               if any(counts[k] for k in ('missing', 'unknown_dob', 'unreviewed', 'source_unresolved'))
               or set(sources) != set(SOURCES) else 'PASS')
    return outcome, dict(counts)


def roster_source_check(root, *, live=False):
    evidence = {'contract': 'CURRENT_PLAYER_IDENTITIES_V1', 'fields': ['player_id', 'name_ko', 'birth_date'],
                'source_status': {alias: 'NOT_CONFIGURED_OR_NOT_READ' for alias in SOURCES},
                'source_proofs': {}, 'authenticated_read': False}
    try:
        local, counts = local_census(root)
        evidence['input_counts'] = counts
        mapping = mapping_from_env('KVL_AUDIT_ROSTER_MAP', SOURCES)
        token = access_token() if live and mapping else None
        sources = {}
        for alias in SOURCES:
            if not live or not token or alias not in mapping:
                evidence['source_status'][alias] = 'NOT_CONFIGURED_OR_NOT_READ'
                continue
            try:
                sources[alias] = read_source(alias, mapping[alias], token)
                evidence['source_status'][alias] = 'READ_AND_VERSION_CHECKED'
                evidence['source_proofs'][alias] = sources[alias]['proof']
            except Exception as error:
                evidence['source_status'][alias] = str(error) if isinstance(error, ContractError) else 'SOURCE_ACCESS_OR_SCHEMA'
        outcome, evidence['comparison'] = compare_identities(local, sources)
        evidence['authenticated_read'] = len(sources) == len(SOURCES)
    except Exception as error:
        outcome = 'NOT VERIFIED'
        evidence['reason'] = str(error) if isinstance(error, ContractError) else 'LOCAL_OR_SOURCE_CONTRACT'
    result = check('drive:roster-full', outcome,
                   count=evidence.get('comparison', {}).get('total', sum(evidence.get('input_counts', {}).values())),
                   note='현재 catalog 입력 전체의 원시 ID·이름·DOB 대조. 원본 미접근·검수 보류·누락은 통과 불가. 대회 소속 이력 검사를 대체하지 않음.',
                   operational=outcome == 'NOT VERIFIED')
    result['evidence'] = evidence
    return result


def public_evidence(value):
    """An explicit output schema: neither filenames from Drive nor row values."""
    safe = {'contract': 'CURRENT_PLAYER_IDENTITIES_V1', 'fields': ['player_id', 'name_ko', 'birth_date']}
    if type(value.get('authenticated_read')) is bool:
        safe['authenticated_read'] = value['authenticated_read']
    if isinstance(value.get('reason'), str) and value['reason'] in REASONS:
        safe['reason'] = value['reason']
    statuses = value.get('source_status', {})
    if isinstance(statuses, dict):
        safe['source_status'] = {k: v for k, v in statuses.items() if k in SOURCES and isinstance(v, str) and v in REASONS}
    proofs = value.get('source_proofs', {})
    if isinstance(proofs, dict):
        safe['source_proofs'] = {}
        for alias, proof in proofs.items():
            if alias not in SOURCES or not isinstance(proof, dict):
                continue
            digest, version = proof.get('normalized_sha256'), proof.get('version')
            if (not isinstance(digest, str) or not re.fullmatch(r'[a-f0-9]{64}', digest)
                    or not isinstance(version, str) or not re.fullmatch(r'[0-9]{1,30}', version)):
                continue
            times = {}
            for field in ('modified_at', 'observed_at'):
                stamp = proof.get(field)
                if not isinstance(stamp, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})', stamp):
                    break
                try:
                    times[field] = datetime.fromisoformat(stamp.replace('Z', '+00:00')).isoformat()
                except ValueError:
                    break
            if len(times) == 2:
                safe['source_proofs'][alias] = dict(normalized_sha256=digest, version=version, **times)
                ledger_digest = proof.get('ledger_sha256')
                if isinstance(ledger_digest, str) and re.fullmatch(r'[a-f0-9]{64}', ledger_digest):
                    safe['source_proofs'][alias]['ledger_sha256'] = ledger_digest
    for key, fields in [('input_counts', INPUTS), ('comparison', (
            'total', 'matched', 'missing', 'conflicts', 'unknown_dob', 'unreviewed', 'source_rows', 'source_unresolved'))]:
        obj = value.get(key, {})
        if isinstance(obj, dict):
            safe[key] = {k: v for k, v in obj.items() if k in fields and type(v) is int and 0 <= v <= 1_000_000}
    return safe
