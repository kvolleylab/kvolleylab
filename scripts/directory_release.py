"""Build a separate web overlay and private server snapshot. Never edit the checkout."""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from directory_boundary import ROOT, MASTER, scan

PREFIX = '/_directory/'
BASE = 'ef309a144fd5d256ad1f71f4620c6f065cbc1ce1'
MEMBER = {
    'inha':'data/domestic/inha_roster_2026.json',
    'danyang':'data/competition/danyang-2026-men-roster-index.json',
    'university':'data/master/player_master_229_v2.json',
    'league':'data/master/player_master_pro_vleague_2026_27_v1.json',
    'school':'data/master/player_master_school_v1.json',
    'school-index':'data/master/school_v2/meta.json',
    'identity':'data/national/player_id_links_v1.json',
    'women-league':'data/domestic/university-u-league-women-2026.json',
    'women-cup':'data/domestic/university-danyang-women-2026.json',
    'league-men':'data/competitions/v-league-men-2026-27/rosters.json',
    'league-women':'data/competitions/v-league-women-2026-27/rosters.json',
    'pro-history':'data/timeline/pro-2026-27.json',
    'timeline':'data/timeline/player_timeline_v1.json',
}
ADMIN = {
    'international':'data/master/player_master_international_v1.json',
    'world':'players.json','growth':'growth_history.json',
    'sample':'data/player_master.json','sample-history':'data/domestic_growth_history.json',
    'entries':'data/entries/vnl-2026-men-v25-status.json',
    'france':'data/vnl/france_v25.json','pair':'data/vnl/v25_argentina_belgium.json',
    'six':'data/vnl/v25_usa_iran_slovenia_germany_serbia_turkiye.json',
    'clubs':'data/international/player-club-registry-2026-27-v1.json',
}
for i in range(1,5):
    MEMBER[f'part-{i}']=f'data/master/school_v2/compact_0{i}.b64'


EXTENDED_ADMIN = {
    "kovo-cup-men": "data/competitions/kovo-cup-men-2026/rosters.json",
    "kovo-cup-women": "data/competitions/kovo-cup-women-2026/rosters.json",
    "university-league-men": "data/competitions/university-league-men-2026/rosters.json",
    "university-league-women": "data/competitions/university-league-women-2026/rosters.json",
    "draft-applicants": "data/draft-applicants/2026-27/applicants.json",
    "draft-player-links": "data/draft-applicants/2026-27/player-links.json",
    "draft-results": "data/draft-applicants/2026-27/results.json",
    "draft-education-v1": "data/draft-applicants/2026-27/education-v1.json",
    "draft-list-details": "data/draft-applicants/2026-27/list-details.json",
    "draft-women-list-details": "data/draft-applicants/2026-27/women-list-details.json",
    "draft-bridge": "data/kovo/official-notices/2026-27/draft_registration_bridge.json",
    "avc-cup": "data/competition/avc-men-cup-2026-men-rosters.json",
    "japan-select": "data/competitions/west-japan-university-select-2026.json",
    "games-women": "data/competitions/asian-games-women-2026/rosters.json",
    "games-men": "data/competitions/asian-games-men-2026/rosters.json",
    "vnl-men-data": "data/competitions/vnl-men-2026/data.json",
    "avc-continental": "data/competitions/avc-men-continental-2026-rosters.json",
    "avc-continental-a": "data/competitions/avc-men-continental-2026-rosters-a.json",
    "avc-continental-b": "data/competitions/avc-men-continental-2026-rosters-b.json",
    "avc-continental-c": "data/competitions/avc-men-continental-2026-rosters-c.json"
}
ADMIN.update(EXTENDED_ADMIN)


def snapshot():
    for name in ('player-cohort','player-national-history-v1','national-team-history'):
        source=(ROOT/f'assets/js/{name}.js').read_text()
        for path in re.findall(r"data/national/(national_team_[a-z0-9_]+)\.json",source):
            MEMBER[path.replace('_','-')]='data/national/'+path+'.json'
    paths={v:k for k,v in (MEMBER|ADMIN).items()}
    private={}
    for path,key in paths.items():
        file=ROOT/path
        if file.resolve()!=file or not file.is_file():
            raise ValueError(path)
        raw=file.read_text()
        value=raw if key.startswith('part-') else json.loads(raw)
        if key=='school-index':
            if [paths[p] for p in value['files']]!=[f'part-{i}' for i in range(1,5)]:
                raise ValueError('School parts changed')
            value['files']=[PREFIX+paths[p] for p in value['files']]
        if key in ('university','league','international'):
            expected='KVL-I-' if key=='international' else 'KVL-P-'
            if not value or not all(p['system']['player_id'].startswith(expected) for p in value):
                raise ValueError(key)
        if key=='timeline':
            private['timeline-all']={'admin':True,'value':value}
            value=[r for r in value if re.fullmatch('KVL-P-[0-9]{6}',r['player_id'])]
        if key in MEMBER and 'KVL-I-' in json.dumps(value):
            raise ValueError('Mixed international scope: '+key)
        private[key]={'admin':key in ADMIN,'value':value}
    return paths, private


def build(destination):
    out=destination.resolve()
    if out==ROOT or ROOT in out.parents or out.exists():
        raise ValueError('Use a new directory outside the checkout')
    _, legacy, refs=scan(BASE)
    readers={k for k,_ in refs}
    if len(readers)!=31 or scan('HEAD')[2]!=refs:
        raise ValueError('Review changed reader inventory')
    paths, private=snapshot()
    web=out/'web'
    out.mkdir(mode=0o700)
    web.mkdir()
    def write(name,body):
        target=web/name
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_text(body)
    # Replace exact literals, including ../ on the legacy domestic pages.
    # Preserve URL query strings. Do not rewrite unrelated schedule fetches.
    pattern=re.compile(r"""(?<=['"])(?:\.\./|\./|/)?("""+'|'.join(map(re.escape,paths))+r""")(?=['"?])""")
    scripts={Path(k).name for k in readers if k.endswith('.js')}
    pages=set()
    # Browser assets change URL together so a cached reader cannot bypass the new client.
    scripts.add('player-workspace-v1.mjs')
    extra_pages={'draft-hub.html','v-league-draft.html','competition-engine.html',
                 'international-competition-vnl-men-2026-v2-prototype.html'}
    extra_readers=('avc-men-roster-runtime.js','national-team-tournament-roster.js',
                   'avc-competition-dashboard.js','kvl-competition-roster-v1.js',
                   'kvl-pc-competition-participants-prototype-v1.js',
                   'kvl-vleague-draft-bridge-v1.js','draft-hub-v2.mjs','draft-board-page.mjs')
    for name in sorted(readers|{p.as_posix() for p in map(Path,subprocess.check_output(
            ['git','-c','core.quotePath=false','ls-files','*.html'],cwd=ROOT,text=True).splitlines())}):
        source=(ROOT/name).read_text()
        if name.startswith('previews/vnl-domestic-v1/') or name in ('index.html','competition-calendar.html'):
            continue
        if name not in readers and name not in extra_pages and not any(x in source for x in extra_readers) and not pattern.search(source) and not any(s in source for s in scripts):
            continue
        result=pattern.sub(lambda m:PREFIX+paths[m[1]],source)
        if name in readers and (source==result or MASTER.search(result.encode())):
            raise ValueError('Unconverted reader '+name)
        if name.endswith('player-school-master-compat-v2.js'):
            result=result.replace("console.error('Full school Player Master failed; using legacy fallback.',err);return nativeFetch(input,init)","throw err")
        if name=='assets/js/national-team.js':
            # Old country pages share one script with an extra closing brace.
            result=result.replace(".join('')}}})();", ".join('')}})();")
        if name=='domestic/profile.html':
            result=result.replace('}catch(error){document.getElementById("name")', '''}catch(error){if(document.getElementById("directory-notice")){document.querySelector("main").replaceChildren();return}document.getElementById("name")''')
        if name.endswith('university-team-detail-v1.js'):
            result=result.replace("}).catch(err=>{console.error(err);main.innerHTML=", "}).catch(err=>{if(document.getElementById('directory-notice')){main.replaceChildren();return}console.error(err);main.innerHTML=")
        if name.endswith('player-search-v2.js'):
            result=result.replace('else window.KVLPlayerCatalogReady=loadCatalog();',
                'else {window.KVLPlayerCatalogReady=loadCatalog();window.KVLPlayerCatalogReady.catch(()=>{});}')
        if name.endswith('kvl-international-countries-v1.js'):
            result=result.replace("const readJSON=async p=>{", """const readJSON=async p=>{
 if(p!=='/_directory/international'){
   const permitted=await readJSON('/_directory/international');
   if(!Array.isArray(permitted)||!permitted.length)throw Error('Administrator access required');
 }""")
        if name.endswith('.html'):
            for script in scripts:
                result=re.sub(re.escape(script)+r'''(?:\?[^"'<>\s]*)?(?=["'])''',script+'?v=directory-read-2',result)
            pages.add(name)
            if name.startswith('archive/'):
                result=result.replace('<head>', '<head><base href="/">',1)
            legacy_loads={'growth-timeline.html':('loadTimeline','timeline'),
                          'player-search.html':('loadPlayers','results'),
                          'domestic/timeline.html':('load','subtitle')}
            if name in legacy_loads:
                loader,target=legacy_loads[name]
                call=loader+'();'
                if result.count(call)!=1: raise ValueError(name)
                result=result.replace(call,loader+"().catch(()=>{document.getElementById('"+target+"').textContent=document.getElementById('directory-notice')?'':'선수 정보를 불러오지 못했습니다.'});")
            result,n=re.subn(r'(<head\b[^>]*>)',r'\1<script src="/assets/js/directory-reader.js?v=3"></script>',result,count=1,flags=re.I)
            if n!=1: raise ValueError(name)
        write(name,result)
    client=(ROOT/'scripts/directory_client.js').read_text()
    dynamic={'/'+p:k for p,k in paths.items() if k in EXTENDED_ADMIN or k in ('league-men','league-women','pro-history')}
    write('assets/js/directory-reader.js',client.replace('/*ROUTES*/null',json.dumps(dynamic)))
    workspace='assets/js/player-workspace-v1.mjs'
    body=pattern.sub(lambda m:PREFIX+paths[m[1]],(ROOT/workspace).read_text()).replace('공개 DB','선수 DB')
    body=body.replace("}catch(err){$('catalogCount').textContent='DB 로딩 오류';",
        "}catch(err){if(document.getElementById('directory-notice')){$('catalogCount').textContent='조회 제한';$('resultCount').textContent='';$('playerGrid').replaceChildren()}else{$('catalogCount').textContent='DB 로딩 오류';")
    if "textContent='조회 제한'" not in body: raise ValueError('Workspace changed')
    write(workspace,body.rstrip()+'}\n')
    removed=legacy|set(paths)
    # Only this mixed schedule/roster document needs a public projection.
    mixed=EXTENDED_ADMIN['vnl-men-data']
    public_feed=dict(private['vnl-men-data']['value'])
    if not public_feed.pop('rosters') or not public_feed['matches']:
        raise ValueError('Review VNL feed')
    write(mixed,json.dumps(public_feed,ensure_ascii=False,separators=(',',':')))
    removed.remove(mixed)
    if len(removed)!=63: raise ValueError('Review protected path inventory')
    # Registration batches and the legacy entry export are offline inputs.
    # The live VNL reader uses the separate status resource in the server bundle.
    offline={'data/entries/vnl-2026-men-v25.json'}
    offline.update(p.relative_to(ROOT).as_posix() for p in (ROOT/'data/seed').rglob('*')
                   if p.is_file() and p.suffix.lower()=='.json')
    if len(offline)!=15 or offline & removed:
        raise ValueError('Review offline input inventory')
    removed.update(offline)
    # The bridge is already handled by the administrator resource list.
    bridge='data/kovo/official-notices/2026-27/draft_registration_bridge.json'
    prefixes=('data/player-updates/', 'data/kovo/official-notices/')
    tracked=subprocess.check_output(['git','-c','core.quotePath=false','ls-files','-z'],cwd=ROOT,text=True).split('\0')[:-1]
    internal={n for n in tracked if n.startswith(prefixes) and n!=bridge}
    internal.update({'data/sources/v-league-2026-27/roster-audit.json',
                     'data/sources/v-league-2026-27/reviewed-notices-20261028.json'})
    if bridge not in tracked or internal & removed or len(internal)!=20:
        raise ValueError('Review automation input inventory')
    removed.update(internal)
    index_path='data/team-rosters/v-league/index.json'
    index=json.loads((ROOT/index_path).read_text())
    for season in index['seasons']:
        for key in ('projection','reviewQueue','changeEvents'):
            if key in season and season.pop(key) not in internal:
                raise ValueError('Review notice index links')
    write(index_path,json.dumps(index,ensure_ascii=False,indent=2)+'\n')
    # Compile only site assets. Never ship tools, SQL or the server bundle.
    for name in tracked:
        file=ROOT/name
        if name in removed or (web/name).exists(): continue
        if name.startswith(('.', 'previews/vnl-domestic-v1/', 'data/seed/', 'scripts/', 'tests/', 'supabase/', 'docs/')) and name!='.nojekyll': continue
        if file.is_symlink() or not file.is_file(): raise ValueError(name)
        if file.suffix in ('.py','.sql','.sh','.cjs','.md'): continue
        (web/name).parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(file,web/name)
    if any((web/name).exists() for name in removed):
        raise ValueError('Protected path present in web output')
    source_hashes={hashlib.sha256((ROOT/name).read_bytes()).digest() for name in removed|{mixed}}
    for candidate in web.rglob('*'):
        if candidate.is_file() and hashlib.sha256(candidate.read_bytes()).digest() in source_hashes:
            raise ValueError('Unretired duplicate '+str(candidate))
    def check_fields(obj):
        if any(k.lower() in ('salaryusd','salary_krw') for k in obj):
            raise ValueError('Unexpected salary field in web data')
        return obj
    for candidate in (web/'data').rglob('*.json'):
        json.loads(candidate.read_text(encoding='utf-8-sig'),object_hook=check_fields)
    for name in [*web.rglob('*.html'),*(web/'assets/js').glob('*.js'),*(web/'assets/js').glob('*.mjs')]:
        body=name.read_bytes()
        if any(marker in body for marker in (b'data/seed/', b'player_master_registration_batch_', b'vnl-2026-men-v25.json')):
            raise ValueError('Offline input referenced by '+str(name))
        without_bridge=body.replace(bridge.encode(),b'')
        if any(prefix.encode() in without_bridge for prefix in prefixes) or any(
                n.encode() in body for n in internal):
            raise ValueError('Automation input referenced by '+str(name))
        if MASTER.search(body): raise ValueError('Unconverted '+str(name))
    (out/'omit.json').write_text(json.dumps(sorted(removed)))
    (out/'server.json').write_text(json.dumps(private,ensure_ascii=False,separators=(',',':')))
    print(f'{len(readers)} readers, {len(pages)} pages, {len(private)} protected resources')
    return readers,pages


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('destination',type=Path,nargs='?')
    parser.add_argument('--pipe',action='store_true')
    args=parser.parse_args()
    if args.pipe:
        import sys
        if sys.stdout.isatty():
            parser.error('Private pipeline only')
        sys.stdout.write(json.dumps(snapshot()[1],ensure_ascii=False,separators=(',',':')))
    elif args.destination:
        build(args.destination)
    else:
        parser.error('Expected an output directory')
