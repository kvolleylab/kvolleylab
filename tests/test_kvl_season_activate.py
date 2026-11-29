"""Offline synthetic authorization/bootstrap tests. No real credentials or writes.

Google calls below are in-memory mocks. Archive receipts and page QA claims are
explicit synthetic fixtures, never evidence for a real season activation.
"""
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import kvl_season_activate as activation
import kvl_season_prepare as preparation
import kvl_season_discovery as discovery
import kvl_vleague_runtime as runtime
import kvl_competition_lifecycle as lifecycle
import kovo_vleague_ops as ops
from test_kvl_season_discovery import source
from test_kvl_competition_lifecycle import SeasonFixture
from test_kvl_season_prepare import snapshot, save

REPO=Path(__file__).resolve().parents[1]
NOW=datetime.fromisoformat('2027-09-01T12:00:00+09:00')
ENV={'GITHUB_REPOSITORY':'kvolleylab/kvolleylab','GITHUB_REF':'refs/heads/main',
     'GITHUB_EVENT_NAME':'workflow_dispatch','GITHUB_ACTOR':'kvolleylab','GITHUB_RUN_ID':'123456789'}


class MemoryGoogle:
    def __init__(self,seed,*,existing=False,timeout=False,accepted=True):
        self.seed=deepcopy(seed);self.calls=[];self.exists=existing;self.timeout=timeout;self.accepted=accepted
        self.sheet_id=seed['sheet_id'];self.sheet_name=seed['sheet_name'];self.values=deepcopy(seed['values'])
        self.document=seed['spreadsheet_id']
    def request(self,method,suffix,body=None):
        self.calls.append((method,suffix,deepcopy(body)))
        if method=='GET' and suffix.startswith('?fields='):
            return {'spreadsheetId':self.document,'sheets':[
                {'properties':{'sheetId':330275994,'title':'경기일정_MASTER'}},
                *([{'properties':{'sheetId':self.sheet_id,'title':self.sheet_name}}] if self.exists else [])]}
        if method=='GET' and suffix.startswith('/values/'):
            assert 'valueRenderOption=FORMULA' in suffix
            return {'values':deepcopy(self.values)}
        if method=='POST':
            assert suffix==':batchUpdate'
            assert len(body['requests'])==2
            assert body['requests'][0]['addSheet']['properties']['sheetId']==self.seed['sheet_id']
            assert body['requests'][1]['updateCells']['start']['sheetId']==self.seed['sheet_id']
            if self.accepted:self.exists=True
            if self.timeout:raise preparation.PreparationError('MASTER_BOOTSTRAP_REQUEST_UNCONFIRMED')
            return {'replies':[{},{}]}
        raise AssertionError('unexpected request')


def simple_seed():
    return {'spreadsheet_id':preparation.MASTER_DOC,'sheet_id':202728,'sheet_name':'경기일정_MASTER_2027_28',
            'range':'A1:S600','values':[preparation.HEADERS.copy()]+[[f'VL2728-M-{n:03d}']+['']*18 for n in range(1,253)]}


class BootstrapTests(unittest.TestCase):
    def test_one_atomic_create_then_formula_readback(self):
        seed=simple_seed();client=MemoryGoogle(seed)
        activation.bootstrap(seed,client)
        self.assertEqual([call[0] for call in client.calls],['GET','POST','GET'])
        requests=client.calls[1][2]['requests']
        self.assertEqual(requests[0]['addSheet']['properties']['gridProperties']['columnCount'],19)
        values=requests[1]['updateCells']['rows'][1]['values']
        self.assertEqual(values[0]['userEnteredValue'],{'stringValue':'VL2728-M-001'})

    def test_existing_exact_tab_is_read_only_and_idempotent(self):
        seed=simple_seed();client=MemoryGoogle(seed,existing=True)
        activation.bootstrap(seed,client);activation.bootstrap(seed,client)
        self.assertTrue(all(call[0]=='GET' for call in client.calls))

    def test_existing_other_tab_and_existing_changed_values_never_written(self):
        for key,value in [('sheet_id',777),('sheet_name','unrelated')]:
            seed=simple_seed();client=MemoryGoogle(seed,existing=True);setattr(client,key,value)
            with self.assertRaisesRegex(preparation.PreparationError,'MASTER_TAB_COLLISION'):
                activation.bootstrap(seed,client)
            self.assertEqual([call[0] for call in client.calls],['GET'])
        client=MemoryGoogle(simple_seed(),existing=True);client.values[1][0]='unrelated'
        with self.assertRaisesRegex(preparation.PreparationError,'MASTER_SEED_READBACK_MISMATCH'):
            activation.bootstrap(simple_seed(),client)
        self.assertTrue(all(c[0]=='GET' for c in client.calls))

    def test_timeout_after_server_acceptance_reads_back_without_post_retry(self):
        seed=simple_seed();client=MemoryGoogle(seed,timeout=True)
        activation.bootstrap(seed,client)
        self.assertEqual([c[0] for c in client.calls],['GET','POST','GET','GET'])

    def test_timeout_without_acceptance_stops_without_post_retry(self):
        seed=simple_seed();client=MemoryGoogle(seed,timeout=True,accepted=False)
        with self.assertRaisesRegex(preparation.PreparationError,'BOOTSTRAP_NOT_CONFIRMED'):
            activation.bootstrap(seed,client)
        self.assertEqual([c[0] for c in client.calls],['GET','POST','GET'])

    def test_formula_or_non_scalar_seed_rejected_even_for_existing_tab_before_any_call(self):
        for value in ['=IMPORTDATA("https://example.test")',True,{},1.5]:
            for existing in (True,False):
                with self.subTest(value=value,existing=existing):
                    seed=simple_seed();seed['values'][1][4]=value;client=MemoryGoogle(seed,existing=existing)
                    with self.assertRaisesRegex(preparation.PreparationError,'SEED_FORMULA_FORBIDDEN'):
                        activation.bootstrap(seed,client)
                    self.assertEqual(client.calls,[])

    def test_trimmed_trailing_empty_cells_and_rows_match(self):
        seed=simple_seed();client=MemoryGoogle(seed,existing=True)
        client.values=[row[:1] if n else row for n,row in enumerate(client.values)]+[[],['']]
        activation.bootstrap(seed,client)

    def test_readback_boolean_formula_extra_row_and_wrong_document_rejected(self):
        for mutate in [lambda c:c.values[1].__setitem__(0,True),
                       lambda c:c.values[1].__setitem__(0,'=1'),
                       lambda c:c.values.append(['unexpected']),
                       lambda c:setattr(c,'document','wrong')]:
            seed=simple_seed();client=MemoryGoogle(seed,existing=True);mutate(client)
            with self.assertRaises(preparation.PreparationError):activation.bootstrap(seed,client)
            self.assertTrue(all(c[0]=='GET' for c in client.calls))


class ActivationTests(unittest.TestCase):
    def setUp(self):
        # Reuse the established complete synthetic archive verifier fixture.
        self.fixture=SeasonFixture();self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
        self.root=self.fixture.root
        original_complete=self.fixture.complete_postseason
        def complete():
            original_complete()
            links={}
            for gender,letter in [('MALE','M'),('FEMALE','W')]:
                short='men' if gender=='MALE' else 'women'
                save(self.root,f'data/competitions/v-league-{short}-2026-27/config.json',
                     json.loads((REPO/f'data/competitions/v-league-{short}-2026-27/config.json').read_text()))
                for n in range(1,8):
                    provider=discovery.GENDERS[gender]+f'{n:03d}'
                    links[f'{gender}-{n}']={'gender':gender,'home_provider_code':provider,'away_provider_code':provider,
                                          'home_code':letter+f'{n:02d}','away_code':letter+f'{n:02d}'}
            save(self.root,'data/kovo/vleague/2026-27/state_v1.json',{'schema_version':1,'season':'2026-27','links':links})
        self.fixture.complete_postseason=complete
        self.fixture.create_synthetic_archive()
        self.old_policy_path='config/automation/vleague-2026-27_v1.json'
        save(self.root,self.old_policy_path,self.fixture.policy)
        save(self.root,'templates/competition-content-v2.starter.json',
             json.loads((REPO/'templates/competition-content-v2.starter.json').read_text()))
        (self.root/'scripts').symlink_to(REPO/'scripts',target_is_directory=True)
        self.sources=source()
        self.sources[discovery.CATALOGUE_URL]['payload'][1].update(openedAt='2027-10-31',closedAt='2028-04-22')
        for gender in discovery.GENDERS:
            for row in self.sources[discovery.schedule_url('024',gender)]['payload']['content']:
                row['gdate']='2027-11-01'
        evidence=discovery.discover(fetcher=self.sources.__getitem__,now=NOW)
        self.prepared=preparation.prepare(self.root,evidence,previous='2026-27')
        self.relative='data/automation/season-proposals/2027-28'
        self.proposal=self.root/self.relative
        preparation.write_proposal(self.root,self.prepared,self.proposal)
        replacements={'2026-27':'2027-28','2026':'2027','2027':'2028'}
        self.policy=json.loads(re.sub(r'2026-27|2026|2027',lambda m:replacements[m[0]],json.dumps(self.fixture.policy)))
        self.policy['archive_manifest_path']=None
        save(self.proposal,'policy-reviewed.json',self.policy)
        self.review={'package_sha256':self.prepared['package_sha256'],'policy_sha256':preparation.sha(self.policy),
                     'reviewed_by':'kvolleylab','status':'READY_FOR_APPROVAL',
                     'page_qa':{w:{'status':'PASS','evidence':'SYNTHETIC TEST CLAIM ONLY'} for w in ['1440','390','360']}}
        save(self.proposal,'review.json',self.review)
        self.sealed=activation.seal(self.root,self.relative)

    def check(self,**kwargs):
        return activation.check(self.root,self.relative,self.sealed['package_sha256'],
                fetcher=self.sources.__getitem__,environment=kwargs.pop('environment',ENV),now=NOW,**kwargs)

    def test_valid_synthetic_preflight_uses_real_archive_and_page_contract_validators(self):
        checked=self.check()
        self.assertEqual(checked['package']['season'],'2027-28')
        self.assertEqual(checked['previous_policy_path'],self.old_policy_path)
        self.assertEqual(checked['seed']['sheet_name'],'경기일정_MASTER_2027_28')

    def test_owner_main_dispatch_required_before_source_or_google_or_file_writes(self):
        for key,value in [('GITHUB_ACTOR','someone'),('GITHUB_REF','refs/heads/feature'),
                          ('GITHUB_EVENT_NAME','schedule'),('GITHUB_REPOSITORY','someone/repo'),('GITHUB_RUN_ID','0')]:
            env={**ENV,key:value};before=snapshot(self.root)
            with patch.object(activation,'discover') as read_source, patch.object(activation,'BootstrapClient') as google:
                with self.assertRaises(preparation.PreparationError):self.check(environment=env)
                read_source.assert_not_called();google.assert_not_called()
            self.assertEqual(snapshot(self.root),before)

    def test_seal_binds_review_and_policy_to_owner_approved_hash(self):
        before=self.sealed['package_sha256']
        self.review['page_qa']['1440']['evidence']='SYNTHETIC CHANGED CLAIM'
        save(self.proposal,'review.json',self.review)
        with self.assertRaisesRegex(preparation.PreparationError,'APPROVED_REVIEW_CHANGED'):self.check()
        sealed=activation.seal(self.root,self.relative)
        self.assertNotEqual(sealed['package_sha256'],before)
        with self.assertRaisesRegex(preparation.PreparationError,'APPROVED_PACKAGE_CHANGED'):self.check()
        self.sealed=sealed;self.check()

    def test_page_qa_requires_all_three_actual_viewport_claims(self):
        self.review['page_qa'].pop('390');save(self.proposal,'review.json',self.review)
        with self.assertRaisesRegex(preparation.PreparationError,'ACTUAL_PAGE_QA_REQUIRED'):
            activation.seal(self.root,self.relative)

    def test_reviewed_policy_must_match_publisher_scope_before_source_or_google(self):
        original=deepcopy(self.policy)
        for mismatch in ('competition_id','gender','slug','expected_regular_matches','swapped_paths'):
            with self.subTest(mismatch=mismatch):
                self.policy=deepcopy(original)
                competitions=self.policy['competitions']
                if mismatch=='competition_id':
                    competitions[0]['competition_id']+='-WRONG'
                    self.policy['schedule_basis']['evidence'][0]['competition_id']+='-WRONG'
                elif mismatch=='gender':
                    # Keep the generic policy internally consistent: the
                    # adapter must still reject labels attached to wrong IDs.
                    for item in competitions:
                        item['gender']='FEMALE' if item['gender']=='MALE' else 'MALE'
                    periods=self.policy['schedule_basis']['division_periods']
                    periods['MALE'],periods['FEMALE']=periods['FEMALE'],periods['MALE']
                elif mismatch=='slug':
                    competitions[0]['slug']+='-wrong'
                    competitions[0]['data_path']='data/competitions/'+competitions[0]['slug']+'/data.json'
                elif mismatch=='expected_regular_matches':
                    competitions[0]['expected_regular_matches']=125
                else:
                    for key in ('slug','data_path'):
                        competitions[0][key],competitions[1][key]=competitions[1][key],competitions[0][key]
                save(self.proposal,'policy-reviewed.json',self.policy)
                self.review['policy_sha256']=preparation.sha(self.policy)
                save(self.proposal,'review.json',self.review)
                self.sealed=activation.seal(self.root,self.relative)
                before=snapshot(self.root)
                with patch.object(activation,'discover') as official, patch.object(activation,'BootstrapClient') as google:
                    with self.assertRaisesRegex(preparation.PreparationError,'POLICY_TARGET_INVALID'):
                        self.check()
                    official.assert_not_called();google.assert_not_called()
                self.assertEqual(snapshot(self.root),before)

    def test_master_seed_tamper_cannot_be_rehashed_into_unrelated_rows(self):
        seed=preparation.read(self.proposal/'master-seed.json');seed['values'][1][8]='wrong-team'
        save(self.proposal,'master-seed.json',seed)
        package=preparation.read(self.proposal/'package.json');package.pop('approval_inputs')
        package['master_seed_sha256']=preparation.sha(seed);save(self.proposal,'package.json',package)
        self.review['package_sha256']=preparation.sha(package);save(self.proposal,'review.json',self.review)
        self.sealed=activation.seal(self.root,self.relative)
        with self.assertRaisesRegex(preparation.PreparationError,'PROPOSAL_SOURCE_MISMATCH'):self.check()

    def test_candidate_payload_change_rejected(self):
        p=self.proposal/'candidate/data/competitions/v-league-men-2027-28/data.json'
        value=preparation.read(p);value['matches'][0]['home']['code']='M07';p.write_bytes(preparation.encode(value))
        with self.assertRaisesRegex(preparation.PreparationError,'CANDIDATE_CHANGED'):self.check()

    def test_unarchived_old_season_is_not_bypassed_by_end_date(self):
        value=preparation.read(self.root/self.old_policy_path);value['archive_manifest_path']=None
        save(self.root,self.old_policy_path,value)
        with self.assertRaisesRegex(preparation.PreparationError,'PREVIOUS_SEASON_ARCHIVE_REQUIRED'):self.check()

    def test_archive_policy_copy_preserves_active_policy_hash(self):
        active=deepcopy(self.fixture.policy);active['archive_manifest_path']=None
        save(self.root,self.old_policy_path,active)
        relative='data/automation/archive/vleague-2026-27-regular/verified_v1/policy_v1.json'
        archived=deepcopy(self.fixture.policy)
        archived['archive_manifest_path']=str(Path(relative).parent/'manifest_v1.json')
        save(self.root,archived['archive_manifest_path'],preparation.read(self.root/self.fixture.policy['archive_manifest_path']))
        save(self.root,relative,archived)
        self.review['previous_archive_policy_path']=relative;save(self.proposal,'review.json',self.review)
        self.sealed=activation.seal(self.root,self.relative)
        checked=self.check()
        self.assertEqual(checked['previous_policy_path'],relative)
        self.assertEqual(preparation.read(self.root/self.old_policy_path),active)
        changed=deepcopy(archived);changed['identity_note']='unauthorized scope change'
        save(self.root,relative,changed)
        with self.assertRaisesRegex(preparation.PreparationError,'PREVIOUS_POLICY_CHANGED'):self.check()

    def test_archive_copy_runtime_namespace_is_checked_before_source_or_google(self):
        for relative in (
            'data/automation/archive/vleague-2026-27-regular/verified_v1/policy_v1.json',
            'data/automation/archive/vleague-2026-27-regular/nested/verified_v1/policy_v1.json',
        ):
            with self.subTest(relative=relative):
                save(self.root,relative,self.fixture.policy)
                self.review['previous_archive_policy_path']=relative
                save(self.proposal,'review.json',self.review);self.sealed=activation.seal(self.root,self.relative)
                before=snapshot(self.root)
                with patch.object(activation,'discover') as official, patch.object(activation,'BootstrapClient') as google:
                    with self.assertRaisesRegex(preparation.PreparationError,'PREVIOUS_ARCHIVE_POLICY_PATH_INVALID'):
                        self.check()
                    official.assert_not_called();google.assert_not_called()
                self.assertEqual(snapshot(self.root),before)

    def test_package_format_and_policy_window_fail_before_source_or_google(self):
        package=preparation.read(self.proposal/'package.json')
        package['format']='unreviewed-format';save(self.proposal,'package.json',package)
        self.review['package_sha256']=preparation.sha({k:v for k,v in package.items() if k!='approval_inputs'})
        save(self.proposal,'review.json',self.review)
        self.sealed=activation.seal(self.root,self.relative)
        with patch.object(activation,'discover') as official, patch.object(activation,'BootstrapClient') as google:
            with self.assertRaisesRegex(preparation.PreparationError,'FORMAT_REVIEW_REQUIRED'):self.check()
            official.assert_not_called();google.assert_not_called()
        package['format']=runtime.REVIEWED_FORMAT;save(self.proposal,'package.json',package)
        shifted=json.loads(re.sub(r'202[78](?=-\d{2}-\d{2})',lambda m:str(int(m[0])+1),json.dumps(self.policy)))
        save(self.proposal,'policy-reviewed.json',shifted)
        self.review['package_sha256']=preparation.sha({k:v for k,v in package.items() if k!='approval_inputs'})
        self.review['policy_sha256']=preparation.sha(shifted);save(self.proposal,'review.json',self.review)
        self.sealed=activation.seal(self.root,self.relative)
        before=snapshot(self.root)
        with patch.object(activation,'discover') as official, patch.object(activation,'BootstrapClient') as google:
            with self.assertRaisesRegex(preparation.PreparationError,'POLICY_TARGET_INVALID'):self.check()
            official.assert_not_called();google.assert_not_called()
        self.assertEqual(snapshot(self.root),before)

    def test_target_collision_detected_before_any_google_request(self):
        checked=self.check()
        target=self.root/'config/automation/vleague-2027-28_v1.json';target.write_text('{"preserve":true}')
        client=MemoryGoogle(checked['seed'])
        with patch.object(lifecycle,'utc_now',return_value=NOW):
            with self.assertRaisesRegex(preparation.PreparationError,'ACTIVATION_TARGET_EXISTS'):
                activation.activate(self.root,checked,client=client)
        self.assertEqual(client.calls,[])
        self.assertEqual(target.read_text(),'{"preserve":true}')

    def activate_synthetic(self):
        checked=self.check();checked['approval']['approved_at']=NOW.isoformat()
        client=MemoryGoogle(checked['seed'])
        with patch.object(lifecycle,'utc_now',return_value=NOW), \
             patch.object(activation,'load_runtime',side_effect=lambda root:runtime.load_runtime(root,now=NOW)):
            activation.activate(self.root,checked,client=client)
        return client

    def commit_synthetic(self):
        if not (self.root/'.git').exists():
            subprocess.run(['git','init','-q','-b','main'],cwd=self.root,check=True,capture_output=True)
        subprocess.run(['git','add','data','config'],cwd=self.root,check=True,capture_output=True)
        subprocess.run(['git','-c','user.name=Synthetic Test','-c','user.email=test@example.invalid',
                        'commit','-qm','Synthetic activation fixture'],cwd=self.root,check=True,capture_output=True)

    def test_same_run_committed_activation_resumes_without_google_or_source_reads(self):
        self.activate_synthetic();self.commit_synthetic()
        before=snapshot(self.root)
        with patch.object(activation,'discover') as official, patch.object(activation,'BootstrapClient') as google:
            checked=self.check()
            result=activation.activate(self.root,checked)
            official.assert_not_called();google.assert_not_called()
        self.assertTrue(checked['already_active'])
        self.assertEqual(result['status'],'ALREADY_ACTIVATED_DEPLOY_PENDING')
        self.assertEqual(len(result['changed_files']),10)
        self.assertEqual(snapshot(self.root),before)

    def test_resume_rejects_different_run_and_uncommitted_activation(self):
        self.activate_synthetic()
        with self.assertRaisesRegex(preparation.PreparationError,'ACTIVATION_RUN_MISMATCH'):
            self.check(environment={**ENV,'GITHUB_RUN_ID':'99999'})
        with self.assertRaisesRegex(preparation.PreparationError,'ACTIVATION_FILES_NOT_COMMITTED'):
            self.check()
        self.commit_synthetic()
        path=self.root/'data/competitions/v-league-men-2027-28/data.json'
        value=preparation.read(path);value['stageLabel']='SYNTHETIC UNCOMMITTED CHANGE';path.write_bytes(preparation.encode(value))
        with self.assertRaisesRegex(preparation.PreparationError,'ACTIVATION_FILES_NOT_COMMITTED'):
            self.check()

    def test_resume_allows_newer_committed_data_without_overwriting_it(self):
        self.activate_synthetic();self.commit_synthetic()
        path=self.root/'data/competitions/v-league-men-2027-28/data.json'
        value=preparation.read(path);value['stageLabel']='SYNTHETIC LATER PUBLISHED METADATA';path.write_bytes(preparation.encode(value))
        self.commit_synthetic();before=path.read_bytes()
        checked=self.check();activation.activate(self.root,checked)
        self.assertEqual(path.read_bytes(),before)

    def test_full_mock_bootstrap_and_local_binding_preserve_old_records(self):
        # Raw-byte policy hashes must preserve legitimate serialization spacing.
        old=self.root/self.old_policy_path
        old.write_text(old.read_text()+'  \n')
        checked=self.check();checked['approval']['approved_at']=NOW.isoformat()
        self.assertEqual(checked['previous_policy_sha256'],hashlib.sha256(old.read_bytes()).hexdigest())
        client=MemoryGoogle(checked['seed']);protected=preparation.protected_hashes(self.root,'2026-27')
        with patch.object(lifecycle,'utc_now',return_value=NOW), \
             patch.object(activation,'load_runtime',side_effect=lambda root:runtime.load_runtime(root,now=NOW)):
            result=activation.activate(self.root,checked,client=client)
        self.assertEqual(result['status'],'ACTIVATED_LOCALLY_NOT_DEPLOYED')
        self.assertEqual(preparation.protected_hashes(self.root,'2026-27'),protected)
        context=runtime.load_runtime(self.root,now=NOW)
        self.assertEqual(context.season,'2027-28')
        self.assertEqual(context.master_sheet_id,202728)
        self.assertEqual([c[0] for c in client.calls],['GET','POST','GET'])
        self.assertTrue(all('2026-27' not in p for p in result['changed_files']))
        self.assertEqual(preparation.read(self.root/'data/competitions/v-league-men-2027-28/data.json')['matches'][0]['status'],'scheduled')


class MemoryPages:
    """Synthetic exact-SHA Pages history; never sends network requests."""
    def __init__(self,commit,builds,*,post_error=None):
        self.commit=commit;self.builds=list(builds);self.post_error=post_error;self.calls=[]
    def request(self,method,path,body=None,**kwargs):
        self.calls.append((method,path))
        if method=='GET' and path==ops.PREFIX:
            return {'full_name':ops.REPOSITORY,'default_branch':'main'}
        if method=='GET' and path==ops.PREFIX+'/pages':
            return {'build_type':'legacy','source':{'branch':'main','path':'/'},'cname':'kvolleylab.com'}
        if method=='GET' and path==ops.PREFIX+'/git/ref/heads/main':
            return {'ref':'refs/heads/main','object':{'type':'commit','sha':self.commit}}
        if method=='GET' and path==ops.PREFIX+'/pages/builds/latest':
            value=self.builds.pop(0) if len(self.builds)>1 else self.builds[0]
            if isinstance(value,Exception):raise value
            return deepcopy(value)
        if method=='POST' and path==ops.PREFIX+'/pages/builds':
            if self.post_error:raise self.post_error
            return {'status':'queued','commit':self.commit,'url':ops.API+ops.PREFIX+'/pages/builds/2'}
        raise AssertionError('unexpected Pages route')


class DeploymentTests(unittest.TestCase):
    def setUp(self):
        self.case=ActivationTests();self.case.setUp();self.addCleanup(self.case.doCleanups)
        self.case.activate_synthetic();self.case.commit_synthetic();self.root=self.case.root
        self.commit=ops.git_head(self.root)
        self.context=runtime.load_runtime(self.root,now=NOW)
        self.elapsed=0
        self.before=snapshot(self.root)
    def build(self,status,number=1):
        return {'status':status,'commit':self.commit,'url':ops.API+ops.PREFIX+f'/pages/builds/{number}',
                'created_at':f'2027-09-01T03:00:0{number}Z','updated_at':f'2027-09-01T03:00:0{number}Z'}
    def deploy(self,client,*,public_pointer=True,environment=None):
        def sleep(seconds):self.elapsed+=seconds
        def public_reader(url,**kwargs):return preparation.read(self.root/urlsplit(url).path.lstrip('/'))
        with patch.dict(os.environ,environment or {**ENV,'KVL_VLEAGUE_PUBLISH_APPROVED':'true'},clear=True), \
             patch.object(activation,'load_runtime',return_value=self.context), \
             patch.object(ops,'DATA_PATHS',tuple(self.context.data_paths.values())), \
             patch.object(ops.GitHubClient,'from_environment',return_value=client), \
             patch.object(ops,'read_public_json',side_effect=public_reader), \
             patch.object(activation,'verify_active_public',return_value=public_pointer), \
             patch.object(activation,'BootstrapClient') as google:
            try:
                return activation.deploy(self.root,self.commit,timeout=5,interval=1,
                    sleeper=sleep,clock=lambda:self.elapsed)
            finally:
                google.assert_not_called();self.assertEqual(snapshot(self.root),self.before)
    def posts(self,client):return [call for call in client.calls if call[0]=='POST']

    def test_failed_approved_build_can_rebuild_once_and_verify_both_data_and_pointer(self):
        client=MemoryPages(self.commit,[self.build('errored'),self.build('errored'),
                                      self.build('queued',2),self.build('built',2)])
        result=self.deploy(client)
        self.assertEqual(result['status'],'DEPLOYED_VERIFIED')
        self.assertEqual(result['expected_sha'],self.commit)
        self.assertEqual(result['verified_files'],list(self.context.data_paths.values()))
        self.assertTrue(result['build_requested']);self.assertEqual(len(self.posts(client)),1)

    def test_existing_approved_build_is_observed_without_duplicate_post(self):
        client=MemoryPages(self.commit,[self.build('queued'),self.build('built')])
        self.assertFalse(self.deploy(client)['build_requested']);self.assertEqual(self.posts(client),[])

    def test_new_failed_build_is_not_hidden_as_old_failure(self):
        client=MemoryPages(self.commit,[self.build('errored'),self.build('errored',2)])
        with self.assertRaisesRegex(preparation.PreparationError,'PAGES_BUILD_FAILED'):self.deploy(client)
        self.assertEqual(len(self.posts(client)),1)

    def test_ambiguous_post_is_not_repeated_and_same_run_retry_observes_accepted_build(self):
        client=MemoryPages(self.commit,[self.build('errored')],post_error=ops.OpsError('NETWORK_ERROR'))
        with self.assertRaisesRegex(ops.OpsError,'NETWORK_ERROR'):self.deploy(client)
        self.assertEqual(len(self.posts(client)),1)
        client.post_error=None;client.builds=[self.build('queued',2),self.build('built',2)]
        self.assertEqual(self.deploy(client)['status'],'DEPLOYED_VERIFIED')
        self.assertEqual(len(self.posts(client)),1)

    def test_retry_cannot_publish_different_run_actor_or_main_sha(self):
        for override,reason in (({'GITHUB_RUN_ID':'99999'},'ACTIVATION_RUN_MISMATCH'),
                                ({'GITHUB_ACTOR':'someone'},'OWNER_MAIN_DISPATCH_REQUIRED')):
            client=MemoryPages(self.commit,[self.build('errored')])
            with self.subTest(override=override), self.assertRaisesRegex(preparation.PreparationError,reason):
                self.deploy(client,environment={**ENV,'KVL_VLEAGUE_PUBLISH_APPROVED':'true',**override})
            self.assertEqual(client.calls,[])
        client=MemoryPages('a'*40,[self.build('errored')])
        with self.assertRaisesRegex(ops.OpsError,'MAIN_HEAD_CHANGED'):self.deploy(client)
        self.assertEqual(self.posts(client),[])

    def test_matching_data_does_not_hide_unverified_public_activation_pointer(self):
        client=MemoryPages(self.commit,[self.build('built')])
        with self.assertRaisesRegex(preparation.PreparationError,'PAGES_ACTIVATION_NOT_VERIFIED'):
            self.deploy(client,public_pointer=False)
        self.assertEqual(len(self.posts(client)),1)


if __name__=='__main__':unittest.main()
