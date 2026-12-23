import json,statistics as st,re,struct
from pathlib import Path
for i in [89,95]:
 root=next(Path('..').glob(str(i)+'-*'))
 rows=[]
 for f in sorted(root.glob('?[Cc]-after.json')):
  if not f.stat().st_size:continue
  n=f.name[:2]
  a,b=[json.loads((root/(n+'-'+k+'.json')).read_text()) for k in ['before','after']]
  assert a['session']==b['session'] and not a['issues'] and not b['issues']
  d=lambda k:b['counters'][k]-a['counters'][k]
  r=[d('ctx1-slot-calls'),d('ctx1-slot-flush-ns')/1e6,d('ctx1-init-flush-ns')/1e6]
  hist={k:d(k) for k in b['counters'] if k.startswith('slot1-') and d(k)}
  if i==95:assert sum(hist.values())==r[0]
  if n.endswith('C'):
   l=(root/(n+'-dual.log')).read_text()
   assert 'errors=0 wrong=0' in l
   x=list(struct.iter_unpack('<13Q',(root/(n+'-dual.bin')).read_bytes()[20:]))
   assert len(x)==1600
   stage=lambda j:int(re.search('STAGE '+str(j)+' (.+)',l)[1])/1e9
   span=max(t[8] for t in x)/1e9-stage(401)
   cmd=[list(map(int,t.split()[1:])) for t in l.splitlines() if t.startswith('CMD ')]
   post=max(t[5]-t[4] for t in cmd if t[1]==0)/1e6
   r+=[post,span]
   rows.append(r)
  print(i,n,*[round(v,4) for v in r],hist)
 if rows:print('avg slot ms per call, median post ms, aggregate pairs/s',sum(t[1] for t in rows)/sum(t[0] for t in rows),st.median(t[3] for t in rows),1600*len(rows)/sum(t[4] for t in rows))
