import runpy,json,tempfile,hashlib
from pathlib import Path
m=runpy.run_path('scripts/member-catalog.py')
with tempfile.TemporaryDirectory() as tmp:
 root=Path(tmp)
 approved={}
 for i,source in enumerate(('229_v2','school_v1','pro_vleague_2026_27_v1','international_v1')):
  row={'system':{'player_id':str(i),'data_scope':'domestic'},'identity':{'nationality':['KOR',None,'USA','KOR'][i],'name_ko':'테스트'},'current_roster':{'team_name':'국내팀'},'memo':'private'}
  values,_=m['project'](row)
  approved[str(i)]=hashlib.sha256(json.dumps(values,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
  path=root/('player_master_'+source+'.json')
  path.write_text(json.dumps([row]))
 assert [v[-1] for v in m['catalog'](root,approved)]==[True,False,False,False]
 assert not any(v[-1] for v in m['catalog'](root,{}))
 assert 'private' not in str(list(m['catalog'](root,approved)))
 approved['0']='stale'
 assert not any(v[-1] for v in m['catalog'](root,approved))
 row['system']['player_id']='0'
 path.write_text(json.dumps([row]))
 try:m['catalog'](root,approved)
 except ValueError:pass
 else:raise AssertionError('duplicate accepted')
print('catalog passed')
