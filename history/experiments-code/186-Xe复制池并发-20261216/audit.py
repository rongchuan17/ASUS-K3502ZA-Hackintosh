from pathlib import Path
import json,sys,statistics as st,ast
for n in sys.argv[1:]:
 data=Path(n+'.err').read_text().splitlines()
 pool,=[x for x in data if x.startswith('POOL ')]
 hits,miss,flight,peak,calls,size=map(int,pool.split()[1:])
 assert calls==hits+miss==1536 and size==6291456 and flight==0
 for part in ['before','after']:
  d=json.load(open(n+'-'+part+'.json'))
  assert not d['issues'] and not d['observations'] and not d['rare']['faultCount']
  assert d['session']==json.load(open('boot.json'))['session']
 t,=[ast.literal_eval(l[3:]) for l in open('gpu.log') if l.startswith(n+' [')]
 assert max(t)<90
 rows=[list(map(float,l.split())) for l in open(n+'.panel')][24:120]
 assert len(rows)==96 and all(r[6]==4 and 0<r[3]<=r[4]<r[5] for r in rows)
 print(n,'alloc',miss,'hit',hits,'peak',peak,'temp',max(t),'gpu ms',round(1000*st.median(r[4]-r[3] for r in rows),3))
