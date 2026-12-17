"""Private offline import. Pipe stdout to psql -X -v ON_ERROR_STOP=1, never a web directory."""
import json,sys,hashlib
from pathlib import Path

def project(row,international=False):
    sysinfo=row['system']
    identity=row['identity']
    roster=row.get('current_roster') or {}
    height=(row.get('physical') or {}).get('height_cm')
    name=identity.get('name_ko') or identity.get('name_en')
    if not name or not sysinfo.get('player_id'): raise ValueError('Missing identity')
    result=[sysinfo['player_id'],name,roster.get('team_name') or roster.get('school_name'),
        roster.get('position') or (row.get('volleyball') or {}).get('position'),
        int(height) if str(height).isdigit() else None,identity.get('nationality')]
    eligible=not international and sysinfo.get('data_scope')=='domestic' and result[-1]=='KOR'
    if not all(v is None or isinstance(v,str) for v in result[:4]+result[5:]):raise ValueError('Non-scalar field')
    return result,eligible

def catalog(root,approved):
    seen={}
    for source in ('229_v2','school_v1','pro_vleague_2026_27_v1','international_v1'):
        data=json.loads((root/('player_master_'+source+'.json')).read_text())
        for row in data if isinstance(data,list) else data['players']:
            values,eligible=project(row,source=='international_v1')
            key=values[0]
            digest=hashlib.sha256(json.dumps(values,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
            if key in seen: raise ValueError('Resolve duplicate identity before import')
            seen[key]=values+[eligible and approved.get(key)==digest]
    if not seen:raise ValueError('Empty catalog')
    return seen.values()

if __name__=='__main__':
    rows=catalog(Path(sys.argv[1]),json.loads(Path(sys.argv[2]).read_text()))
    def cell(v):
        if v is None:return r'\N'
        return str(v).replace('\\','\\\\').replace('\t','\\t').replace('\n','\\n').replace('\r','\\r')
    print('BEGIN;\nDELETE FROM kvl_portal.players;\nCOPY kvl_portal.players(id,name,team,position,height,nationality,domestic_reviewed) FROM stdin;')
    for row in rows:print('\t'.join(map(cell,row)))
    print('\\.\nCOMMIT;')
