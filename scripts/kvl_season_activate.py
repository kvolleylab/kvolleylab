#!/usr/bin/env python3
"""Owner-approved activation of an exact reviewed season proposal.

No activation is reachable from discovery. Bootstrap may create one new named
MASTER tab; it never rewrites an existing tab. Ambiguous writes require readback
before any retry. Approval, archive, source, candidate and MASTER receipts bind
one season. The following scheduled publisher handles actual score publication.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, build_opener

from kvl_season_prepare import read, encode, sha, require, safe_path, protected_hashes, prepare, PreparationError
from kvl_season_discovery import discover, NoRedirect
from kvl_vleague_runtime import (load_runtime, RuntimeContext, RuntimeConfigError, REVIEWED_FORMAT,
    validate_policy_scope, validate_archive_policy_path, validate_policy_window)
from kvl_competition_lifecycle import validate_policy, evaluate

REPO='kvolleylab/kvolleylab'

def authorization(environment=None):
    e=os.environ if environment is None else environment
    require(e.get('GITHUB_REPOSITORY')==REPO and e.get('GITHUB_REF')=='refs/heads/main'
        and e.get('GITHUB_EVENT_NAME')=='workflow_dispatch' and e.get('GITHUB_ACTOR')=='kvolleylab',
        'OWNER_MAIN_DISPATCH_REQUIRED')
    require(re.fullmatch(r'[1-9]\d*',e.get('GITHUB_RUN_ID','')) is not None,'APPROVAL_RUN_REQUIRED')
    return {'approved_by':'kvolleylab','approved_at':datetime.now(timezone.utc).isoformat(),
        'approval_run_url':f"https://github.com/{REPO}/actions/runs/{e['GITHUB_RUN_ID']}"}

def seal(root,proposal):
    """Bind reviewed policy and viewport evidence before owner approves a hash."""
    root=Path(root).resolve();proposal=safe_path(root,proposal)
    require(proposal.is_relative_to(root/'data/automation/season-proposals'),'PROPOSAL_PATH_INVALID')
    package=read(proposal/'package.json');base={k:v for k,v in package.items() if k!='approval_inputs'}
    require(base.get('schema_version')==1 and base.get('status')=='PREPARED_NOT_ACTIVE','PACKAGE_STATUS_INVALID')
    policy=read(proposal/'policy-reviewed.json');validate_policy(policy)
    review=read(proposal/'review.json')
    require(review.get('package_sha256')==sha(base) and review.get('policy_sha256')==sha(policy)
            and review.get('reviewed_by')=='kvolleylab' and review.get('status')=='READY_FOR_APPROVAL','REVIEW_BINDING_REQUIRED')
    require(set(review.get('page_qa',{}))=={'1440','390','360'}
            and all(isinstance(v,dict) and v.get('status')=='PASS' and isinstance(v.get('evidence'),str)
                    and v['evidence'] for v in review['page_qa'].values()),'ACTUAL_PAGE_QA_REQUIRED')
    package={**base,'approval_inputs':{'policy_sha256':sha(policy),'review_sha256':sha(review)}}
    target=proposal/'package.json';tmp=proposal/'package.json.tmp'
    require(not tmp.exists(),'SEAL_TEMP_TARGET_EXISTS')
    tmp.write_bytes(encode(package));tmp.replace(target)
    return {'status':'SEALED_NOT_APPROVED','season':package['season'],'package_sha256':sha(package)}


def resume_checked(root,proposal,package,expected_sha,context,approval,now=None):
    """Resume only the same approved workflow run after its activation was committed."""
    pointer=read(root/'config/automation/vleague-active.json')
    receipt=read(safe_path(root,pointer['approval_path']))
    require(receipt['approval_run_url']==approval['approval_run_url']
            and receipt['package_sha256']==expected_sha,'ACTIVATION_RUN_MISMATCH')
    require(package['season']==context.season and package['season_id']==context.season_id
            and protected_hashes(root,package['previous_season'])==package['previous_files_sha256'],
            'PREVIOUS_RECORDS_CHANGED')
    policy=read(root/context.policy_path);review=read(proposal/'review.json')
    require(package.get('approval_inputs')=={'policy_sha256':sha(policy),'review_sha256':sha(review)},
            'APPROVED_REVIEW_CHANGED')
    previous=read(safe_path(root,context.previous_policy_path))
    state=evaluate(root,previous,now=now)
    require(state['phase']=='ARCHIVED','PREVIOUS_SEASON_ARCHIVE_REQUIRED')
    expected={f'data/competitions/v-league-{g}-{context.season}/{f}.json'
              for g in ('men','women') for f in ('config','data')}|{context.state_path}
    require(set(package['files'])==expected,'CANDIDATE_SCOPE_INVALID')
    for relative,expected_hash in package['files'].items():
        target=safe_path(root,relative)
        require(target.is_file(),'ACTIVATION_COMMIT_INCOMPLETE')
        # Natural publishers may advance new data/state after activation. Only
        # immutable page configuration must still equal the approved draft.
        if relative.endswith('/config.json'):
            require(hashlib.sha256(target.read_bytes()).hexdigest()==expected_hash,'ACTIVATED_CONFIG_CHANGED')
    public_path='config/automation/vleague-active-public.json'
    public=read(root/public_path)
    require(public=={'schema_version':1,'active':True,'season':context.season,
        'previous_season':package['previous_season'],'starts_at':policy['update_window']['starts_at'],
        'ends_at':policy['update_window']['ends_at'],'approval_reference':receipt['approval_run_url']},
        'ACTIVATION_PUBLIC_POINTER_CHANGED')
    changed=sorted(expected|{context.policy_path,pointer['runtime_path'],pointer['approval_path'],
                            public_path,'config/automation/vleague-active.json'})
    for command in (['git','ls-files','--error-unmatch','--',*changed],
                    ['git','diff','--quiet','HEAD','--',*changed]):
        result=subprocess.run(command,cwd=root,capture_output=True,text=True,timeout=20)
        require(result.returncode==0,'ACTIVATION_FILES_NOT_COMMITTED')
    for gender in ('men','women'):
        directory=root/'data/competitions'/f'v-league-{gender}-{context.season}'
        result=subprocess.run(['node',str(root/'scripts/scaffold-competition-v2.cjs'),'--check',str(directory)],
                              cwd=root,capture_output=True,text=True,timeout=60)
        require(result.returncode==0,'CANDIDATE_PAGE_CONTRACT_FAILED')
    result={'status':'ALREADY_ACTIVATED_DEPLOY_PENDING','already_active':True,'season':context.season,
            'changed_files':changed,'master_readback_verified':True,'approval_run_url':receipt['approval_run_url']}
    return {'already_active':True,'package':package,'receipt':result}


def check(root, proposal, expected_sha, *, fetcher=None, environment=None, now=None):
    approval=authorization(environment)
    root=Path(root).resolve(); proposal=safe_path(root,proposal)
    require(proposal.is_relative_to(root/'data/automation/season-proposals'),'PROPOSAL_PATH_INVALID')
    package=read(proposal/'package.json')
    require(re.fullmatch(r'[0-9a-f]{64}',expected_sha or '') is not None and sha(package)==expected_sha,
        'APPROVED_PACKAGE_CHANGED')
    require(package.get('schema_version')==1 and package.get('status')=='PREPARED_NOT_ACTIVE','PACKAGE_STATUS_INVALID')
    require(package.get('format')==REVIEWED_FORMAT,'FORMAT_REVIEW_REQUIRED')
    season=package['season']; previous=package['previous_season']
    require(re.fullmatch(r'20\d{2}-\d{2}',season) is not None
        and season==f"{int(previous[:4])+1}-{(int(previous[:4])+2)%100:02d}", 'SEASON_SEQUENCE_INVALID')
    context=load_runtime(root,now=now)
    if context.season==season:
        return resume_checked(root,proposal,package,expected_sha,context,approval,now=now)
    require(context.season==previous,'ACTIVE_SEASON_CHANGED')
    require(protected_hashes(root,previous)==package['previous_files_sha256'],'PREVIOUS_RECORDS_CHANGED')
    review=read(proposal/'review.json')
    active_policy=read(root/context.policy_path)
    previous_policy_path=review.get('previous_archive_policy_path',context.policy_path)
    archive_prefix=f'data/automation/archive/vleague-{previous}-regular/'
    require(isinstance(previous_policy_path,str) and (previous_policy_path==context.policy_path or
            (previous_policy_path.startswith(archive_prefix) and previous_policy_path.endswith('/policy_v1.json'))),
            'PREVIOUS_ARCHIVE_POLICY_PATH_INVALID')
    previous_policy=read(safe_path(root,previous_policy_path))
    try:
        validate_archive_policy_path(previous,previous_policy_path,previous_policy.get('archive_manifest_path'))
    except RuntimeConfigError:
        # A missing manifest is reported by the established archive-state gate.
        if previous_policy.get('archive_manifest_path') is not None:
            raise PreparationError('PREVIOUS_ARCHIVE_POLICY_PATH_INVALID') from None
    require({k:v for k,v in previous_policy.items() if k!='archive_manifest_path'}==
            {k:v for k,v in active_policy.items() if k!='archive_manifest_path'},'PREVIOUS_POLICY_CHANGED')
    state=evaluate(root,previous_policy,now=now)
    require(state['phase']=='ARCHIVED','PREVIOUS_SEASON_ARCHIVE_REQUIRED')
    policy=read(proposal/'policy-reviewed.json')
    validate_policy(policy)
    try:
        validate_policy_scope(policy, RuntimeContext(season=season, season_id=package['season_id']))
        validate_policy_window(policy, previous_policy, season)
    except RuntimeConfigError:
        raise PreparationError('POLICY_TARGET_INVALID') from None
    expected_paths={f'data/competitions/v-league-{g}-{season}/{f}.json'
        for g in ('men','women') for f in ('config','data')}|{f'data/kovo/vleague/{season}/state_v1.json'}
    require(set(package['files'])==expected_paths,'CANDIDATE_SCOPE_INVALID')
    files={}
    for rel,expected in package['files'].items():
        require(not safe_path(root,rel).exists(),'TARGET_ALREADY_EXISTS')
        raw=safe_path(proposal/'candidate',rel).read_bytes()
        require(hashlib.sha256(raw).hexdigest()==expected,'CANDIDATE_CHANGED')
        files[rel]=json.loads(raw)
    # Review artifacts must be refreshed after any candidate/policy change.
    base={k:v for k,v in package.items() if k!='approval_inputs'}
    require(package.get('approval_inputs')=={'policy_sha256':sha(policy),'review_sha256':sha(review)},
            'APPROVED_REVIEW_CHANGED')
    require(review.get('package_sha256')==sha(base) and review.get('policy_sha256')==sha(policy)
        and review.get('reviewed_by')=='kvolleylab' and review.get('status')=='READY_FOR_APPROVAL',
        'REVIEW_BINDING_REQUIRED')
    require(set(review.get('page_qa',{}))=={'1440','390','360'}
        and all(v.get('status')=='PASS' and isinstance(v.get('evidence'),str) and v['evidence']
                for v in review['page_qa'].values()),'ACTUAL_PAGE_QA_REQUIRED')
    require(policy['season']==season and policy['automation_id']==f'vleague-{season}-regular'
        and policy['identity_state_path']==f'data/kovo/vleague/{season}/state_v1.json'
        and {c['data_path'] for c in policy['competitions']}=={p for p in expected_paths if p.endswith('/data.json')}
        and policy['archive_manifest_path'] is None,'POLICY_TARGET_INVALID')
    require(policy['schedule_basis']['first_fixture_day']==package['official_window']['starts_on']
        and policy['schedule_basis']['last_fixture_day']==package['official_window']['ends_on'],'OFFICIAL_WINDOW_CHANGED')
    fresh=discover(previous,fetcher=fetcher,now=now)
    matches=[c for c in fresh['candidates'] if c['season']==season and c['season_id']==package['season_id']]
    require(len(matches)==1 and matches[0]['status']=='CANDIDATE_READY'
        and matches[0]['revision']==package['candidate_revision'],'OFFICIAL_PROPOSAL_CHANGED')
    regenerated=prepare(root,fresh,previous=previous,candidate_index=fresh['candidates'].index(matches[0]))
    require(regenerated['package']['files']==package['files']
        and regenerated['package']['master_seed_sha256']==package['master_seed_sha256'], 'PROPOSAL_SOURCE_MISMATCH')
    seed=read(proposal/'master-seed.json')
    require(sha(seed)==package['master_seed_sha256'] and {k:v for k,v in seed.items() if k!='values'}==package['master'],
        'MASTER_SEED_CHANGED')
    require(seed['spreadsheet_id']==context.master_spreadsheet_id
        and seed['sheet_name']=='경기일정_MASTER_'+season.replace('-','_')
        and seed['sheet_id']==int(season[:4]+season[5:]) and seed['sheet_id']!=context.master_sheet_id
        and seed['sheet_name']!=context.master_sheet_name and seed['range']=='A1:S600', 'MASTER_SCOPE_INVALID')
    require(len(seed['values'])==253 and all(len(row)==19 for row in seed['values']), 'MASTER_SEED_SIZE_INVALID')
    require(all(not any(row[13:16]) for row in seed['values'][1:]),'BOOTSTRAP_SCORE_FORBIDDEN')
    # Actual new config/data validation, using only code on trusted main.
    for gender in ('men','women'):
        directory=proposal/'candidate/data/competitions'/f'v-league-{gender}-{season}'
        process=subprocess.run(['node',str(root/'scripts/scaffold-competition-v2.cjs'),'--check',str(directory)],
            cwd=root,capture_output=True,text=True,timeout=60)
        require(process.returncode==0,'CANDIDATE_PAGE_CONTRACT_FAILED')
    return {'package':package,'files':files,'seed':seed,'policy':policy,'approval':approval,
        'previous_policy_path':previous_policy_path,'previous_policy':previous_policy,
        'previous_policy_sha256':hashlib.sha256(safe_path(root,previous_policy_path).read_bytes()).hexdigest(),
        'previous_archive_sha256':state['archive_manifest_sha256'],
        'active_policy_path':context.policy_path,'active_policy_sha256':sha(active_policy)}

class BootstrapClient:
    """Exact Google workbook route. No redirect, no raw credential/error output."""
    def __init__(self,spreadsheet_id,token):
        require(re.fullmatch(r'[A-Za-z0-9_-]{20,}',spreadsheet_id) is not None and bool(token),'MASTER_AUTH_REQUIRED')
        self.base='https://sheets.googleapis.com/v4/spreadsheets/'+spreadsheet_id
        self.token=token; self.opener=build_opener(NoRedirect())
    def request(self,method,suffix,body=None):
        require((method=='GET' and (suffix.startswith('?fields=') or suffix.startswith('/values/')))
            or (method=='POST' and suffix==':batchUpdate'),'BOOTSTRAP_ROUTE_FORBIDDEN')
        req=Request(self.base+suffix,data=encode(body) if body is not None else None,method=method,
            headers={'Authorization':'Bearer '+self.token,'Content-Type':'application/json'})
        try:
            with self.opener.open(req,timeout=25) as r:
                raw=r.read(2_000_001)
                require(r.status==200 and r.geturl()==self.base+suffix and len(raw)<=2_000_000,'BOOTSTRAP_RESPONSE_INVALID')
            return json.loads(raw)
        except (HTTPError,URLError,OSError,ValueError):
            raise PreparationError('MASTER_BOOTSTRAP_REQUEST_UNCONFIRMED') from None

def bootstrap(seed,client):
    require(isinstance(seed.get('values'),list) and len(seed['values'])==253
            and all(isinstance(row,list) and len(row)==19 for row in seed['values']), 'MASTER_SEED_SIZE_INVALID')
    require(all(type(value) in (str,int) and not (isinstance(value,str) and value.startswith('='))
                for row in seed['values'] for value in row),'SEED_FORMULA_FORBIDDEN')
    fields='spreadsheetId,sheets(properties(sheetId,title))'
    def metadata():
        value=client.request('GET','?'+urlencode({'fields':fields}))
        require(value.get('spreadsheetId')==seed['spreadsheet_id'],'MASTER_DOCUMENT_MISMATCH')
        return value
    meta=metadata()
    tabs=[s['properties'] for s in meta.get('sheets',[])]
    hits=[s for s in tabs if s['sheetId']==seed['sheet_id'] or s['title']==seed['sheet_name']]
    def readback():
        path='/values/'+quote("'"+seed['sheet_name']+"'!A1:S600",safe='')
        value=client.request('GET',path+'?'+urlencode({'valueRenderOption':'FORMULA'})).get('values',[])
        # Sheets trims empty trailing cells/rows. Compare normalized cell values,
        # rejecting formulas and every nonempty value beyond the exact seed.
        require(isinstance(value,list) and all(isinstance(r,list) and len(r)<=19
                and all(type(cell) in (str,int,float) for cell in r) for r in value),'MASTER_SEED_READBACK_MISMATCH')
        padded=[r+['']*(19-len(r)) for r in value]
        while padded and not any(padded[-1]):padded.pop()
        require(padded==seed['values'],'MASTER_SEED_READBACK_MISMATCH')
    if hits:
        require(len(hits)==1 and hits[0]['sheetId']==seed['sheet_id'] and hits[0]['title']==seed['sheet_name'],
            'MASTER_TAB_COLLISION')
        readback(); return
    rows=[]
    for row in seed['values']:
        values=[]
        for value in row:
            require(type(value) in (str,int) and not (isinstance(value,str) and value.startswith('=')), 'SEED_FORMULA_FORBIDDEN')
            values.append({'userEnteredValue':{'numberValue':value} if type(value)==int else {'stringValue':value}})
        rows.append({'values':values})
    body={'requests':[
        {'addSheet':{'properties':{'sheetId':seed['sheet_id'],'title':seed['sheet_name'],
            'gridProperties':{'rowCount':600,'columnCount':19,'frozenRowCount':1}}}},
        {'updateCells':{'start':{'sheetId':seed['sheet_id'],'rowIndex':0,'columnIndex':0},'rows':rows,'fields':'userEnteredValue'}}]}
    try:client.request('POST',':batchUpdate',body)
    except PreparationError:
        # Never replay an ambiguous write. Read verifies whether atomic batch was accepted.
        meta=metadata()
        require(any(s.get('properties',{}).get('sheetId')==seed['sheet_id']
            and s['properties'].get('title')==seed['sheet_name'] for s in meta.get('sheets',[])), 'BOOTSTRAP_NOT_CONFIRMED')
    readback()

def activate(root,checked,*,client=None):
    if checked.get('already_active') is True:
        return checked['receipt']
    require(client is not None,'MASTER_AUTH_REQUIRED')
    root=Path(root).resolve();p=checked['package'];season=p['season']
    require(protected_hashes(root,p['previous_season'])==p['previous_files_sha256'],'PREVIOUS_RECORDS_CHANGED')
    context=load_runtime(root)
    require(context.season==p['previous_season'] and context.policy_path==checked['active_policy_path']
            and sha(read(root/context.policy_path))==checked['active_policy_sha256'],'ACTIVE_SEASON_CHANGED')
    require(hashlib.sha256(safe_path(root,checked['previous_policy_path']).read_bytes()).hexdigest()==checked['previous_policy_sha256'],
            'PREVIOUS_POLICY_CHANGED')
    archive_state=evaluate(root,checked['previous_policy'])
    require(archive_state['phase']=='ARCHIVED' and archive_state['archive_manifest_sha256']==checked['previous_archive_sha256'],
            'PREVIOUS_SEASON_ARCHIVE_CHANGED')
    policy_path=f'config/automation/vleague-{season}_v1.json'
    runtime_path=f'config/automation/vleague-{season}-runtime_v1.json'
    approval_path=f'data/automation/approvals/vleague-{season}.json'
    runtime={'schema_version':1,'season':season,'season_id':p['season_id'],'format':p['format'],
        'master':{k:v for k,v in p['master'].items() if k in ('spreadsheet_id','sheet_id','sheet_name')},
        'policy_path':policy_path,'policy_sha256':sha(checked['policy'])}
    previous=checked['previous_policy'];archive_path=previous['archive_manifest_path']
    approval={'schema_version':1,'status':'APPROVED','season':season,**checked['approval'],
        'runtime_sha256':sha(runtime),'package_sha256':sha(p),'master_readback_verified':True,
        'master_seed_sha256':p['master_seed_sha256'],
        'previous_archive':{'path':archive_path,'sha256':hashlib.sha256(safe_path(root,archive_path).read_bytes()).hexdigest(),
            'season':p['previous_season'],'policy_path':checked['previous_policy_path'],'policy_sha256':checked['previous_policy_sha256']}}
    files={**checked['files'],policy_path:checked['policy'],runtime_path:runtime,approval_path:approval}
    pointer={'schema_version':1,'status':'ACTIVE','runtime_path':runtime_path,'runtime_sha256':sha(runtime),
        'approval_path':approval_path,'approval_sha256':sha(approval)}
    public={'schema_version':1,'active':True,'season':season,'previous_season':p['previous_season'],
        'starts_at':checked['policy']['update_window']['starts_at'],'ends_at':checked['policy']['update_window']['ends_at'],
        'approval_reference':approval['approval_run_url']}
    files['config/automation/vleague-active-public.json']=public
    # Preflight all immutable destinations before writing anything; pointers are
    # written last and are the only existing files allowed to change.
    for rel in files:
        if rel!='config/automation/vleague-active-public.json': require(not safe_path(root,rel).exists(),'ACTIVATION_TARGET_EXISTS')
    files['config/automation/vleague-active.json']=pointer
    for rel in files:
        require(not safe_path(root,rel).with_suffix('.tmp').exists(),'ACTIVATION_TEMP_TARGET_EXISTS')
    bootstrap(checked['seed'],client)
    for rel,value in files.items():
        path=safe_path(root,rel);path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix('.tmp')
        tmp.write_bytes(encode(value));tmp.replace(path)
    require(protected_hashes(root,p['previous_season'])==p['previous_files_sha256'],'PREVIOUS_RECORDS_CHANGED')
    require(load_runtime(root).season==season,'ACTIVATION_READBACK_FAILED')
    return {'status':'ACTIVATED_LOCALLY_NOT_DEPLOYED','season':season,'changed_files':sorted(files),
        'master_readback_verified':True,'approval_run_url':approval['approval_run_url']}

def verify_active_public(expected, commit, *, timeout=20):
    require(re.fullmatch(r'[0-9a-f]{40}', commit or '') is not None,'INVALID_COMMIT')
    url='https://kvolleylab.com/config/automation/vleague-active-public.json?kvl_verify='+commit
    try:
        with build_opener(NoRedirect()).open(Request(url, headers={'Cache-Control':'no-cache','Accept':'application/json'}),timeout=timeout) as response:
            raw=response.read(10001)
            return response.status==200 and response.geturl()==url and len(raw)<=10000 and json.loads(raw)==expected
    except (HTTPError,URLError,OSError,ValueError):return False

def deploy(root,commit,*,timeout=240,interval=5,sleeper=time.sleep,clock=time.monotonic):
    # A newly approved preseason page can deploy before match-write window opens.
    # Reuse strict existing Pages client, SHA and JSON verification, without
    # authorizing source/MASTER writes or relaxing the normal publisher clock.
    import kovo_vleague_ops as ops
    require(1<=timeout<=240 and 1<=interval<=30,'INVALID_WAIT_LIMIT')
    authorization()
    root=Path(root).resolve();context=load_runtime(root)
    require(not context.legacy,'ACTIVATION_POINTER_REQUIRED')
    pointer=read(root/'config/automation/vleague-active.json');approval=read(root/pointer['approval_path'])
    require(approval['approval_run_url']==f"https://github.com/{REPO}/actions/runs/{os.environ['GITHUB_RUN_ID']}",
        'ACTIVATION_RUN_MISMATCH')
    client=ops.GitHubClient.from_environment();ops.preflight(root,client=client,expected_sha=commit)
    expected=ops.expected_data(root)
    expected_public=read(root/'config/automation/vleague-active-public.json')
    deadline=clock()+timeout
    def read_build():
        return ops.read_build_with_retry(client,deadline=deadline,sleeper=sleeper,clock=clock)
    def public_verified():
        remaining=deadline-clock()
        require(remaining>0,'PAGES_ACTIVATION_NOT_VERIFIED')
        valid=all(v is True for v in ops.verify_public(expected,commit,ops.read_public_json,
                timeout=min(10,remaining/3)).values())
        remaining=deadline-clock()
        return valid and remaining>0 and verify_active_public(expected_public,commit,timeout=min(10,remaining/2))
    def same_error(build):
        return ops.canonical({key:build.get(key) for key in ('url','created_at','updated_at','commit','status')})
    def receipt(requested):
        require(clock()<deadline,'PAGES_ACTIVATION_NOT_VERIFIED')
        require(ops.remote_head(client,timeout=min(20,deadline-clock()))==commit,'MAIN_CHANGED_DURING_ACTIVATION')
        require(clock()<deadline,'PAGES_ACTIVATION_NOT_VERIFIED')
        return ops.deployment_receipt(root,expected,commit,requested)
    build=read_build()
    verified=bool(build and build['commit']==commit and build['status']=='built' and public_verified())
    if verified:return receipt(False)
    current_in_progress=bool(build and build['commit']==commit and build['status'] in ('queued','building'))
    request_build=not current_in_progress
    if request_build and (not build or build['commit']!=commit):
        # A branch build may have appeared since the first read. Do not create
        # a second job when the exact approved commit is already queued/built.
        build=read_build()
        if build and build['commit']==commit and build['status'] in ('queued','building','built'):
            request_build=False
    previous_error=same_error(build) if build and build['status']=='errored' else None
    requested=False
    if request_build:
        authorization();ops.check_context()
        require(ops.remote_head(client)==commit,'MAIN_CHANGED_DURING_ACTIVATION')
        remaining=deadline-clock();require(remaining>0,'PAGES_ACTIVATION_NOT_VERIFIED')
        # One explicit request only. An ambiguous POST is never retried; a
        # same-run workflow retry observes its result before considering a job.
        response=client.request('POST',ops.PREFIX+'/pages/builds',{},timeout=min(20,remaining))
        ops.validate_build_request(response,commit);requested=True
    while clock()<deadline:
        require(ops.remote_head(client)==commit,'MAIN_CHANGED_DURING_ACTIVATION')
        build=read_build()
        if build and build['commit']==commit and build['status']=='built':
            if public_verified():return receipt(requested)
        if build and build['commit']==commit and build['status']=='errored':
            # The latest endpoint can briefly retain the old failed build
            # after accepting a rebuild. A distinct failed build still stops.
            require(requested and same_error(build)==previous_error,'PAGES_BUILD_FAILED')
        remaining=deadline-clock()
        if remaining<=0:break
        sleeper(min(interval,remaining))
    raise PreparationError('PAGES_ACTIVATION_NOT_VERIFIED')

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('mode',choices=['seal','check','activate','deploy'])
    parser.add_argument('--root',type=Path,default=Path('.'));parser.add_argument('--proposal')
    parser.add_argument('--approved-package-sha256');parser.add_argument('--sha');parser.add_argument('--output',type=Path,required=True)
    a=parser.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    try:
        if a.mode=='seal':result=seal(a.root,a.proposal)
        elif a.mode=='deploy':result=deploy(a.root,a.sha)
        else:
            checked=check(a.root,a.proposal,a.approved_package_sha256)
            result=(checked['receipt'] if checked.get('already_active') else
                    {'status':'READY_FOR_OWNER_ACTIVATION','already_active':False,'season':checked['package']['season']})
            if a.mode=='activate':
                if checked.get('already_active'):
                    result=activate(a.root,checked)
                else:
                    client=BootstrapClient(checked['seed']['spreadsheet_id'],os.environ.get('KVL_GOOGLE_ACCESS_TOKEN',''))
                    result=activate(a.root,checked,client=client)
        (a.output/'receipt.json').write_bytes(encode(result));print(json.dumps(result));return 0
    except Exception as e:
        # Source/network/provider payloads and OAuth errors never reach artifacts.
        reason=str(e) if isinstance(e,PreparationError) and re.fullmatch('[A-Z0-9_]+',str(e)) else 'SEASON_ACTIVATION_REJECTED'
        (a.output/'receipt.json').write_bytes(encode({'status':'BLOCKED','reason':reason}))
        print(reason);return 1
if __name__=='__main__':raise SystemExit(main())
