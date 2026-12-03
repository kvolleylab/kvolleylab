'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),{createHash}=require('node:crypto');
const api=require('../assets/js/kvl-vleague-draft-bridge-v1.js');
const root=path.resolve(__dirname,'..'),ID='KVL-P-001527';
const json=file=>JSON.parse(fs.readFileSync(path.join(root,file),'utf8'));
const digest=value=>createHash('sha256').update(JSON.stringify(value)).digest('hex');
function fixture(){
 const bridge=json(api.SOURCE),men=json('data/competitions/v-league-men-2026-27/rosters.json');
 const women=json('data/competitions/v-league-women-2026-27/rosters.json');
 const existing=['data/master/player_master_229_v2.json','data/master/player_master_school_v1.json',
  'data/master/player_master_pro_vleague_2026_27_v1.json'].flatMap(json);
 const evidence={nationalLinks:json('data/national/player_id_links_v1.json'),
  applicants:json(api.APPLICANT_SOURCE),links:json(api.IDENTITY_LINK_SOURCE)};
 const profile=bridge.profiles.find(x=>x.system.player_id===ID);
 const registration=bridge.registered.find(x=>x.player_id===ID);
 const national=evidence.nationalLinks.links.find(x=>x.player_id===ID);
 const applicant=evidence.applicants.applicants.find(x=>x.applicant_id===registration.applicant_id);
 const link=evidence.links.links.find(x=>x.player_id===ID);
 const current=men[registration.team_code].players.find(x=>x.name===registration.name&&Number(x.number)===registration.number);
 return {bridge,men,women,existing,evidence,profile,registration,national,applicant,link,current};
}
const execute=f=>api.activeProfiles(f.existing,f.bridge,f.men,f.women,f.evidence);
const target=f=>execute(f).find(p=>p.system.player_id===ID);

test('national-only reviewed DOB and provenance survive the registered professional overlay without changing source inputs',()=>{
 const f=fixture(),before=digest(f),p=target(f);
 assert.ok(!f.existing.some(x=>x.system.player_id===ID));
 assert.ok(p,'reviewed national-only player must retain the professional overlay');
 assert.ok(p.identity.birth_date===f.national.birth_date,'preserve exact existing DOB without logging it');
 assert.equal(p.identity.birth_year,f.registration.birth_year);
 assert.equal(p.system.player_id,ID);assert.equal(p.system.competition_level,'professional');
 assert.equal(p.current_roster.team_code,f.registration.team_code);
 assert.equal(p.source_ref.identity_preservation.link_source,api.IDENTITY_LINK_SOURCE);
 assert.ok(p.source_ids.includes('KVL-NATIONAL-PLAYER-ID-LINK'));
 assert.ok(p.source_ids.includes('KVL-SRC-KOVO-NOTICE-'+f.registration.registration_notice_id));
 assert.deepEqual(p.roster_history,f.profile.roster_history,'do not invent national-team enrollment history');
 assert.equal(digest(f),before,'all original inputs remain byte-equivalent objects');
 assert.equal(execute(f).length,28);assert.equal(new Set(execute(f).map(p=>p.system.player_id)).size,28);
});

const invalid=[
 ['missing reviewed link file',f=>delete f.evidence.links],
 ['missing applicant file',f=>delete f.evidence.applicants],
 ['unverified profile link',f=>f.link.profile_verified=false],
 ['unmatched link',f=>f.link.status='needs_review'],
 ['wrong player link',f=>f.link.player_id='KVL-P-999999'],
 ['wrong applicant link',f=>f.link.applicant_id='KVL-DA-INVALID'],
 ['duplicate link',f=>f.evidence.links.links.push(structuredClone(f.link))],
 ['duplicate national ID',f=>f.evidence.nationalLinks.links.push(structuredClone(f.national))],
 ['duplicate applicant',f=>f.evidence.applicants.applicants.push(structuredClone(f.applicant))],
 ['national name mismatch',f=>f.national.name_ko='synthetic-mismatch'],
 ['applicant name mismatch',f=>f.applicant.name='synthetic-mismatch'],
 ['applicant gender mismatch',f=>f.applicant.gender='W'],
 ['profile gender mismatch',f=>f.profile.identity.gender='W'],
 ['registration gender mismatch',f=>f.registration.gender='W'],
 ['applicant birth year mismatch',f=>f.applicant.birth_year+=1],
 ['profile birth year mismatch',f=>f.profile.identity.birth_year+=1],
 ['registration birth year mismatch',f=>f.registration.birth_year+=1],
 ['missing full DOB',f=>f.national.birth_date=''],
 ['year-only DOB',f=>f.national.birth_date='2001'],
 ['nonexistent calendar DOB',f=>f.national.birth_date='2001-02-30'],
 ['profile DOB conflict',f=>f.profile.identity.birth_date='2001-01-01'],
 ['current roster DOB conflict',f=>f.current.dob='2001-01-01'],
 ['unverified applicant',f=>f.applicant.record_status='UNVERIFIED'],
 ['nonpublic applicant',f=>f.applicant.access_level='PRIVATE'],
 ['withdrawn applicant',f=>f.applicant.application_status='withdrawn'],
 ['unreviewed source link',f=>f.link.evidence=[]],
 ['malformed reviewed source evidence',f=>f.link.evidence=[null]],
 ['wrong official applicant source',f=>f.applicant.source_url='https://invalid.example/source'],
 ['wrong official link evidence',f=>f.link.evidence[0].official_source='https://invalid.example/source'],
 ['wrong source season',f=>f.evidence.links.season='2027-28'],
 ['wrong profile club',f=>f.profile.current_roster.team_code='KAL'],
 ['wrong profile club name',f=>f.profile.current_roster.team_name='synthetic-mismatch'],
 ['wrong profile number',f=>f.profile.current_roster.jersey_number+=1],
 ['wrong profile source',f=>f.profile.source_ref.registration_source='https://kovo.co.kr/news/official-notices/1'],
 ['wrong profile source file',f=>f.profile.source_ref.file='data/unreviewed.json'],
 ['wrong registration notice',f=>f.registration.registration_notice_id=1],
 ['wrong registration event',f=>f.registration.registration_event_id='1-01'],
 ['changed current source',f=>f.current.registrationSource='https://kovo.co.kr/news/official-notices/1'],
 ['changed current number',f=>f.current.number+=1],
 ['changed current player ID',f=>f.current.playerId='KVL-P-999999'],
 ['duplicate current registration',f=>f.men[f.registration.team_code].players.push(structuredClone(f.current))],
 ['duplicate current candidate with conflicting ID',f=>f.men[f.registration.team_code].players.push({...structuredClone(f.current),playerId:'KVL-P-999999'})],
 ['duplicate current candidate with stale notice',f=>f.men[f.registration.team_code].players.push({...structuredClone(f.current),registrationSource:'https://kovo.co.kr/news/official-notices/1'})],
 ['no current club',f=>delete f.men[f.registration.team_code]],
];
for(const [name,change] of invalid)test('national DOB recovery rejects '+name,()=>{
 const f=fixture();change(f);const before=digest(f);
 assert.equal(target(f),undefined,'unsafe professional overlay must not displace national fallback');
 assert.equal(digest(f),before,'rejected evidence must remain unchanged');
});

test('all 26 reused IDs remain blocked even when synthetic candidate fields agree',()=>{
 for(let n=1620;n<=1645;n++){
  const f=fixture(),id='KVL-P-'+String(n).padStart(6,'0');
  f.registration.player_id=id;f.profile.system.player_id=id;f.national.player_id=id;f.link.player_id=id;
  f.existing=f.existing.filter(p=>p.system.player_id!==id);
  f.evidence.nationalLinks.links=[f.national];
  assert.equal(execute(f).some(p=>p.system.player_id===id),false,'legacy collision ID '+id);
 }
});

test('an existing master identity is not overwritten by national-only recovery',()=>{
 const f=fixture();const old=structuredClone(f.profile);
 old.identity.birth_date='2001-01-01';old.system.competition_level='university';
 f.existing.push(old);
 const p=target(f);
 assert.ok(p.identity.birth_date===old.identity.birth_date);
 assert.equal(p.source_ref.identity_preservation,undefined);
 assert.ok(!p.source_ids.includes('KVL-NATIONAL-PLAYER-ID-LINK'));
});
