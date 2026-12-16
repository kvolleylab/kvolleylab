"""Preparation safety tests. Fixtures are synthetic, never runtime evidence."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import kvl_season_discovery as discovery
import kvl_season_prepare as prepare
from test_kvl_season_discovery import source


REPO = Path(__file__).resolve().parents[1]


def snapshot(root):
    return {str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob('*') if p.is_file()}


def save(root, relative, value):
    path=root/relative; path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(prepare.encode(value))


def previous_repository(root):
    links={}
    for gender, (short, letter, _) in prepare.DIVISIONS.items():
        digit=discovery.GENDERS[gender]
        participants=[{'code':letter+f'{i:03d}', 'name':f'이전 팀 {i}', 'logo':f'/old-{letter}{i}.svg'}
                      for i in range(1,8)]
        save(root, f'data/competitions/v-league-{short}-2026-27/data.json',
             {'participants':participants,'matches':[{'id':f'VL2627-{letter}-001','score':[3,0]}],
              'standings':{'rows':[{'points':99}]},'rosters':{'private_existing_identity':'preserve'}})
        config=json.loads((REPO/f'data/competitions/v-league-{short}-2026-27/config.json').read_text())
        save(root, f'data/competitions/v-league-{short}-2026-27/config.json',config)
        for i in range(1,8):
            links[f'{gender}-{i}']={'gender':gender,'home_provider_code':digit+f'{i:03d}',
                                  'home_code':letter+f'{i:03d}','away_provider_code':digit+f'{i:03d}',
                                  'away_code':letter+f'{i:03d}'}
    save(root, 'data/kovo/vleague/2026-27/state_v1.json', {'schema_version':1,'season':'2026-27','links':links})
    save(root, 'templates/competition-content-v2.starter.json',
         json.loads((REPO/'templates/competition-content-v2.starter.json').read_text()))
    save(root, 'data/competitions/kovo-cup-men-2026/data.json', {'must':'remain unchanged'})
    save(root, 'data/players/identity.json', {'existing':'ID must remain unchanged'})


def observed():
    values=source()
    return discovery.discover(fetcher=values.__getitem__,now='2027-09-01T00:00:00Z')


class PreparationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)/'repo'; self.root.mkdir()
        previous_repository(self.root)
        self.before=snapshot(self.root)

    def tearDown(self):
        self.temp.cleanup()

    def prepare(self, evidence=None):
        return prepare.prepare(self.root, evidence or observed(), previous='2026-27')

    def test_complete_draft_preserves_previous_records_and_ids(self):
        result=self.prepare()
        self.assertEqual(snapshot(self.root), self.before)
        self.assertEqual(result['status'],'PREPARED_NOT_ACTIVE')
        self.assertEqual(result['package']['season'],'2027-28')
        self.assertTrue(all('2027-28' in p for p in result['files']))
        self.assertIn('PREVIOUS_SEASON_ARCHIVE_REQUIRED',result['blockers'])
        self.assertEqual(len(result['files']),5)
        for short, letter in [('men','M'),('women','W')]:
            data=result['files'][f'data/competitions/v-league-{short}-2027-28/data.json']
            self.assertEqual([t['code'] for t in data['participants']], [letter+f'{i:03d}' for i in range(1,8)])
            self.assertEqual(len(data['matches']),126)
            self.assertEqual(len({m['id'] for m in data['matches']}),126)
            self.assertTrue(all(m['id'].startswith(f'VL2728-{letter}-') for m in data['matches']))
            self.assertEqual(data['rosters'],{})
            self.assertEqual(data['standings'],{'rows':[]})
        for path, value in result['files'].items():
            self.assertEqual(result['package']['files'][path],prepare.sha(value))
        for path, value in result['package']['previous_files_sha256'].items():
            self.assertEqual(value,self.before[path])

    def test_master_seed_252_rows_header_and_blank_scores_even_observed_results(self):
        evidence=observed()
        candidate=evidence['candidates'][0]
        first=candidate['matches'][0]
        first.update(status='final',end_time='20:35',sets_won={'home':3,'away':0},
                     sets=[{'home':25,'away':23},{'home':25,'away':20},{'home':25,'away':18}])
        candidate['revision']=discovery.candidate_revision(candidate)
        result=self.prepare(evidence)
        seed=result['master_seed']['values']
        self.assertEqual(len(seed),253)
        self.assertEqual(seed[0],prepare.HEADERS)
        self.assertEqual(len({r[0] for r in seed[1:]}),252)
        self.assertTrue(all(r[12]=='예정' and r[13:16]==['','',''] for r in seed[1:]))
        game=result['files']['data/competitions/v-league-men-2027-28/data.json']['matches'][0]
        self.assertEqual(game['status'],'scheduled')
        self.assertNotIn('sets_won',game)
        self.assertNotIn('score',game)
        self.assertNotIn('sets',game)
        self.assertEqual(result['package']['master_seed_sha256'],prepare.sha(result['master_seed']))

    def test_duplicate_provider_match_id_blocked_even_rehashed(self):
        evidence=observed(); candidate=evidence['candidates'][0]
        candidate['matches'][1]['source_key']=candidate['matches'][0]['source_key']
        candidate['matches'][1]['number']=candidate['matches'][0]['number']
        candidate['revision']=discovery.candidate_revision(candidate)
        with self.assertRaises(discovery.DiscoveryError): self.prepare(evidence)
        self.assertEqual(snapshot(self.root), self.before)

    def test_new_unmapped_team_blocks_without_guessing_id(self):
        evidence=observed(); candidate=evidence['candidates'][0]
        candidate['teams']['MALE'][0]['provider_code']='1099'
        for game in candidate['matches']:
            if game['gender']=='MALE':
                for side in ('home','away'):
                    if game[side]['provider_code']=='1001': game[side]['provider_code']='1099'
        candidate['revision']=discovery.candidate_revision(candidate)
        with self.assertRaisesRegex(prepare.PreparationError,'NEW_TEAM_ID_REVIEW_REQUIRED'):
            self.prepare(evidence)
        self.assertEqual(snapshot(self.root),self.before)

    def test_two_provider_teams_cannot_reuse_one_local_team_id(self):
        path=self.root/'data/kovo/vleague/2026-27/state_v1.json'
        value=prepare.read(path)
        value['links']['MALE-2'].update(home_code='M001',away_code='M001')
        path.write_bytes(prepare.encode(value))
        with self.assertRaisesRegex(prepare.PreparationError,'TEAM_ID_ALIAS_CONFLICT'):
            self.prepare()

    def test_existing_new_season_page_or_identity_state_never_overwritten(self):
        for relative in ['data/competitions/v-league-men-2027-28', 'data/kovo/vleague/2027-28']:
            with self.subTest(relative=relative):
                p=self.root/relative;p.mkdir(parents=True)
                marker=p/'keep.json'; marker.write_text('{"keep":true}')
                before=snapshot(self.root)
                with self.assertRaisesRegex(prepare.PreparationError,'SEASON_ALREADY_EXISTS'):
                    self.prepare()
                self.assertEqual(snapshot(self.root),before)
                marker.unlink();p.rmdir()

    def test_false_ready_flags_invalid_suffix_and_forged_revision_fail(self):
        for mutate in [lambda c:c.update(revision='0'*64),
                       lambda c:c.update(season='2027-99'),
                       lambda c:c['teams']['MALE'].append(c['teams']['MALE'][0]),
                       lambda c:c['matches'][0].update(sets_won={'home':3,'away':3})]:
            evidence=observed();mutate(evidence['candidates'][0])
            with self.assertRaises(discovery.DiscoveryError):self.prepare(evidence)
        self.assertEqual(snapshot(self.root),self.before)

    def test_current_season_binding_and_failed_empty_discovery_not_hidden(self):
        evidence=observed();evidence['current_season']='2025-26'
        with self.assertRaisesRegex(prepare.PreparationError,'DISCOVERY_SCHEMA_INVALID'):
            self.prepare(evidence)
        with self.assertRaisesRegex(prepare.PreparationError,'DISCOVERY_NOT_READY'):
            self.prepare({'schema_version':1,'current_season':'2026-27','status':'FAILED','candidates':[]})

    def test_written_package_hash_is_exact_and_overwrite_is_blocked(self):
        result=self.prepare(); out=Path(self.temp.name)/'proposal'
        prepare.write_proposal(self.root,result,out)
        self.assertEqual(hashlib.sha256((out/'package.json').read_bytes()).hexdigest(),result['package_sha256'])
        for relative, sha in result['package']['files'].items():
            self.assertEqual(hashlib.sha256((out/'candidate'/relative).read_bytes()).hexdigest(),sha)
        before=snapshot(out)
        with self.assertRaises(FileExistsError):prepare.write_proposal(self.root,result,out)
        self.assertEqual(snapshot(out),before)
        self.assertEqual(snapshot(self.root),self.before)

    def test_no_next_season_is_idempotent_and_writes_no_candidates(self):
        evidence={'schema_version':1,'current_season':'2026-27','status':'NO_NEXT_SEASON','candidates':[]}
        result=self.prepare(evidence);out=Path(self.temp.name)/'quiet'
        prepare.write_proposal(self.root,result,out)
        before=snapshot(out)
        prepare.write_proposal(self.root,result,out)
        self.assertEqual(snapshot(out),before)
        self.assertEqual(list(before),['status.json'])
        self.assertEqual(snapshot(self.root),self.before)

    def test_output_cannot_pollute_protected_tree_or_existing_nonempty_directory(self):
        result=self.prepare()
        quiet={'status':'NO_NEXT_SEASON'}
        for relative in ['.', 'data/kovo/vleague/2026-27', 'data/competitions/v-league-men-2026-27',
                         'config/automation', 'data/automation/season-proposals']:
            for value in [result,quiet]:
                with self.subTest(relative=relative,state=value['status']), self.assertRaises(prepare.PreparationError):
                    prepare.write_proposal(self.root,value,self.root/relative)
        out=Path(self.temp.name)/'unrelated';out.mkdir();(out/'keep.txt').write_text('preserve')
        with self.assertRaisesRegex(prepare.PreparationError,'OUTPUT_ALREADY_EXISTS'):
            prepare.write_proposal(self.root,quiet,out)
        self.assertEqual((out/'keep.txt').read_text(),'preserve')
        self.assertEqual(snapshot(self.root),self.before)

    def test_explicit_repository_proposal_directory_allowed(self):
        out=self.root/'data/automation/season-proposals/2027-28'
        prepare.write_proposal(self.root,self.prepare(),out)
        self.assertTrue((out/'package.json').is_file())
        self.assertEqual({p:v for p,v in snapshot(self.root).items() if p in self.before},self.before)

    def test_safe_path_rejects_escape_and_absolute(self):
        for value in ['../../secret', '/tmp/secret','data\\secret']:
            with self.assertRaises(prepare.PreparationError):prepare.safe_path(self.root,value)


if __name__=='__main__': unittest.main()
