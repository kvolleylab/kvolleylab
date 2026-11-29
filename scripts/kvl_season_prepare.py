#!/usr/bin/env python3
"""Prepare an isolated next-season operating proposal; no credentials or remote writes.

Discovery is evidence, not permission to activate. A complete official regulations
review and the previous season's verified archive are required by the activation
gate. Existing matches, rosters, standings and source identity state are read only.
"""
from __future__ import annotations
import argparse
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import sys

from kvl_season_discovery import discover, digest, DiscoveryError, season_year, validate_candidate

DIVISIONS = {'MALE': ('men', 'M', '남자부'), 'FEMALE': ('women', 'W', '여자부')}
MASTER_DOC = '180no_j27R_uw2adWH2BiWbbZ6QUWKVblqymIqNvkBU8'
HEADERS = ['MatchID', 'SeasonID', '성별', '라운드', '단계', '날짜', '요일', '시간(KST)', '홈팀', '원정팀', '경기장', '도시', '상태', '홈세트', '원정세트', '세트스코어', 'SourceURL', '검증상태', '비고']

class PreparationError(ValueError):
    pass

def require(ok, code):
    if not ok: raise PreparationError(code)

def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))

def encode(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode()

def sha(value):
    return hashlib.sha256(encode(value)).hexdigest()

def safe_path(root, relative):
    require(isinstance(relative,str) and '\\' not in relative and not Path(relative).is_absolute()
            and '..' not in Path(relative).parts, 'UNSAFE_PATH')
    path=(Path(root)/relative).resolve()
    require(path.is_relative_to(Path(root).resolve()), 'PATH_OUTSIDE_ROOT')
    return path

def protected_hashes(root, season):
    paths=[f'data/competitions/v-league-{g}-{season}' for g in ('men','women')]
    paths += [f'data/kovo/vleague/{season}']
    return {str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest()
            for rel in paths for p in sorted((root/rel).rglob('*')) if p.is_file()}

def team_mapping(root, previous):
    links=read(root/f'data/kovo/vleague/{previous}/state_v1.json')['links']
    mapping={g:{} for g in DIVISIONS}
    for item in links.values():
        for side in ('home','away'):
            code=item.get(f'{side}_provider_code'); local=item.get(f'{side}_code')
            if not code or not local: continue
            prior=mapping[item['gender']].setdefault(code,local)
            require(prior==local,'PREVIOUS_TEAM_ID_CONFLICT')
    return mapping

def page_config(root, previous, season, gender, official_name):
    slug_gender, letter, label=DIVISIONS[gender]
    config=deepcopy(read(root/f'data/competitions/v-league-{slug_gender}-{previous}/config.json'))
    slug=f'v-league-{slug_gender}-{season}'
    config.update(slug=slug, modules=[])
    config['competition'].update(competitionId=f'KVL-COMP-VLEAGUE-{letter}-{season}',
        season=season,displayName=f'{season} V-리그 {label}',officialName=f'{official_name} · {label}')
    config['seo']={'title':f'{season} V-리그 {label} | K-Volley Lab','description':f'{season} V-리그 공식 경기일정과 결과'}
    structure=config['structure']
    structure['roster']={'mode':'none'}
    structure['overviewTeamOrder']='source'
    structure['heroTagline']=f'{official_name} · {label}'
    if 'knockout' in structure:
        structure['knockout'].pop('periods',None)
        structure['knockout'].pop('periodSource',None)
    if 'calendarDisplay' in structure:
        structure['calendarDisplay']['events']=[]
    config['hero']['alt']=f'V-리그 {label}'
    # Reuse presentation assets only, never last season's competition data.
    return config

def prepare(root, discovery, *, previous, candidate_index=0):
    root=Path(root).resolve()
    require(isinstance(discovery,dict) and discovery.get('schema_version')==1
            and discovery.get('current_season')==previous,'DISCOVERY_SCHEMA_INVALID')
    candidates=discovery.get('candidates',[])
    require(isinstance(candidates,list),'DISCOVERY_SCHEMA_INVALID')
    if not candidates:
        require(discovery.get('status')=='NO_NEXT_SEASON','DISCOVERY_NOT_READY')
        return {'schema_version':1,'status':'NO_NEXT_SEASON','files':{},'blockers':[]}
    require(type(candidate_index) is int and 0 <= candidate_index < len(candidates),'CANDIDATE_INDEX_INVALID')
    candidate=candidates[candidate_index]
    if candidate.get('status')=='WAITING_FOR_SCHEDULE':
        return {'schema_version':1,'status':'WAITING_FOR_SCHEDULE','files':{},'blockers':[]}
    validate_candidate(candidate)
    season=candidate['season']
    require(season_year(season)==season_year(previous)+1,'NON_ADJACENT_SEASON_REVIEW_REQUIRED')
    require(not (root/f'data/kovo/vleague/{season}').exists(),'SEASON_ALREADY_EXISTS')
    require(candidate['status']=='CANDIDATE_READY'
        and candidate['rules']['reviewed_format']=='7_TEAMS_6_ROUNDS_126_MATCHES','FORMAT_REVIEW_REQUIRED')
    mapping=team_mapping(root,previous)
    files={}; seed=[HEADERS]; prefix='VL'+season[2:4]+season[5:]
    blockers=['OFFICIAL_REGULATIONS_REVIEW_REQUIRED','PREVIOUS_SEASON_ARCHIVE_REQUIRED',
              'CANDIDATE_PAGE_QA_REQUIRED','MASTER_BOOTSTRAP_AND_READBACK_PENDING']
    protected=protected_hashes(root,previous)
    for gender,(short,letter,label) in DIVISIONS.items():
        slug=f'v-league-{short}-{season}'
        require(not (root/f'data/competitions/{slug}').exists(),'SEASON_ALREADY_EXISTS')
        old=read(root/f'data/competitions/v-league-{short}-{previous}/data.json')
        old_teams={p['code']:p for p in old['participants']}
        participants=[]
        for team in candidate['teams'][gender]:
            code=mapping[gender].get(team['provider_code'])
            require(code in old_teams,'NEW_TEAM_ID_REVIEW_REQUIRED')
            participants.append({'code':code,'name':team['name'],'fullName':team['name'],
                'en':code,'group':'정규리그','logo':old_teams[code].get('logo','')})
        require(len({p['code'] for p in participants})==7,'TEAM_ID_ALIAS_CONFLICT')
        data=read(root/'templates/competition-content-v2.starter.json')
        data.update(status='upcoming',stageLabel=f'{label} · 새 시즌 준비',teamCount=7,
            groupCount=6,matchCount=126,knockoutTeamCount=4,participants=participants,
            dateLabel=f"{candidate['opened_at']} ~ {candidate['closed_at']}",
            locationLabel='대한민국',venueLabel='공식 경기장 기준',
            genderLinks={g:f'/competition-engine.html?competition=v-league-{g}-{season}' for g in ('men','women')},
            standings={'rows':[]},regularSeasonComplete=False)
        # Discovery does not publish even genuine historical/live results: these
        # must pass a fresh normal publisher observation + MASTER readback later.
        games=sorted((m for m in candidate['matches'] if m['gender']==gender),key=lambda m:m['number'])
        require(len(games)==126,'MATCH_COUNT_INVALID')
        for index,m in enumerate(games,1):
            mid=f'{prefix}-{letter}-{index:03d}'
            data['matches'].append({'id':mid,'date':m['date'],'time':m['time'],
                'stage':f"{m['round']}라운드",'pool':'','round':'',
                'home':{'code':mapping[gender][m['home']['provider_code']]},
                'away':{'code':mapping[gender][m['away']['provider_code']]},
                'venueLabel':m['venue'],'localTimeLabel':f"한국 현지 {m['time']} KST",
                'status':'scheduled','officialSourceKey':m['source_key'],'source':m['source_url']})
            d=date.fromisoformat(m['date'])
            seed.append([mid,f'v-league-{season}','남자' if gender=='MALE' else '여자',m['round'],
                '정규리그',m['date'],'월화수목금토일'[d.weekday()],m['time'],m['home']['name'],
                m['away']['name'],m['venue'],'','예정','','','',m['source_url'],'공식 일정 확인',''])
        files[f'data/competitions/{slug}/config.json']=page_config(root,previous,season,gender,candidate['official_name'])
        files[f'data/competitions/{slug}/data.json']=data
    files[f'data/kovo/vleague/{season}/state_v1.json']={'schema_version':1,'season':season,'links':{}}
    table={'spreadsheet_id':MASTER_DOC,'sheet_id':int(season[:4]+season[5:]),
        'sheet_name':'경기일정_MASTER_'+season.replace('-','_'),'range':'A1:S600','values':seed}
    package={'schema_version':1,'status':'PREPARED_NOT_ACTIVE','season':season,'previous_season':previous,
        'season_id':candidate['season_id'],'format':'kovo-vleague-7x6-v1',
        'candidate_revision':candidate['revision'],'source_evidence':[discovery['catalogue'],*candidate['evidence']],
        'official_window':{'starts_on':candidate['opened_at'],'ends_on':candidate['closed_at']},
        'master':{k:v for k,v in table.items() if k!='values'},'master_seed_sha256':sha(table),
        'files':{p:sha(v) for p,v in files.items()},'previous_files_sha256':protected,
        'blockers':blockers,'policy_review_path':'policy-reviewed.json',
        'activation_requires':'owner approval of exact package digest after all review gates; no activation by discovery'}
    return {'schema_version':1,'status':'PREPARED_NOT_ACTIVE','package':package,
        'package_sha256':sha(package),'files':files,'master_seed':table,'blockers':blockers}

def write_proposal(root, result, output):
    output=Path(output).resolve(); root=Path(root).resolve()
    allowed=(root/'data/automation/season-proposals').resolve()
    require(output!=root and (not output.is_relative_to(root) or
            (output.is_relative_to(allowed) and output!=allowed)), 'OUTPUT_MUST_BE_PROPOSAL')
    if result['status'] in ('NO_NEXT_SEASON','WAITING_FOR_SCHEDULE'):
        marker=encode({'status':result['status']})
        if output.exists():
            require(output.is_dir(),'OUTPUT_ALREADY_EXISTS')
            children=list(output.iterdir())
            if children:
                require(len(children)==1 and children[0].name=='status.json'
                        and children[0].is_file() and not children[0].is_symlink()
                        and children[0].read_bytes()==marker,'OUTPUT_ALREADY_EXISTS')
                return
        output.mkdir(parents=True,exist_ok=True)
        (output/'status.json').write_bytes(marker); return
    output.mkdir(parents=True,exist_ok=False)
    (output/'package.json').write_bytes(encode(result['package']))
    (output/'master-seed.json').write_bytes(encode(result['master_seed']))
    package=result['package'];season=package['season']
    policy_path=root/f"config/automation/vleague-{package['previous_season']}_v1.json"
    if policy_path.exists():
        proposed=deepcopy(read(policy_path))
        proposed.update(season=season,automation_id=f'vleague-{season}-regular',archive_manifest_path=None,
            identity_state_path=f'data/kovo/vleague/{season}/state_v1.json')
        first=package['official_window']['starts_on'];last=package['official_window']['ends_on']
        proposed['update_window'].update(starts_at=first+'T00:00:00+09:00',
            ends_at=(date.fromisoformat(last)+timedelta(days=8)).isoformat()+'T00:00:00+09:00')
        proposed['schedule_basis']={
            'first_fixture_day':first,'last_fixture_day':last,
            'observed_at':package['source_evidence'][0]['observed_at'],
            'repository_commit':None,'source':'KOVO_OFFICIAL_REGULATIONS_REVIEW_REQUIRED',
            'postseason_format':deepcopy(proposed.get('schedule_basis',{}).get('postseason_format')),
            'evidence':[], 'note':'Official catalogue dates observed; official regulations, full phase envelope and rules require review. No inherited regulations evidence.'}
        proposed['competitions']=[{'competition_id':f'KVL-COMP-VLEAGUE-{letter}-{season}',
            'slug':f'v-league-{short}-{season}','gender':gender,
            'data_path':f'data/competitions/v-league-{short}-{season}/data.json','expected_regular_matches':126}
            for gender,(short,letter,_) in DIVISIONS.items()]
        (output/'policy-proposed.json').write_bytes(encode(proposed))

    for relative,value in result['files'].items():
        p=safe_path(output/'candidate',relative); p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(encode(value))
    (output/'REVIEW.md').write_text(f"# {result['package']['season']} V-리그 준비안\n\n상태: PREPARED_NOT_ACTIVE\n\nPackage SHA256: `{result['package_sha256']}`\n\n"+
        '\n'.join('- '+x for x in result['blockers'])+'\n\n현재 시즌 파일·MASTER·배포는 변경하지 않았습니다. 공식 운영요강으로 policy-reviewed.json을 완성하고 새 페이지 QA를 기록한 뒤 소유자가 정확한 package hash를 승인해야 합니다.\n',encoding='utf-8')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,default=Path('.'))
    p.add_argument('--current-season',default='2026-27');p.add_argument('--discovery',type=Path)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    try:
        observed=read(a.discovery) if a.discovery else discover(a.current_season)
        result=prepare(a.root,observed,previous=a.current_season)
        write_proposal(a.root,result,a.output)
        print(json.dumps({'status':result['status'],'package_sha256':result.get('package_sha256'),'blockers':result['blockers']}))
    except (PreparationError,DiscoveryError) as e:
        print(str(e),file=sys.stderr);return 1
    return 0
if __name__=='__main__':raise SystemExit(main())
