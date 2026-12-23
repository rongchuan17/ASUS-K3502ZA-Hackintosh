import json,ast,statistics as st
from pathlib import Path
for n in ['a0','a1','h0','h1']:
 a,b=[json.load(open(n+'-'+s+'.json')) for s in ('ready','after')]
 assert a['session']==b['session']==json.load(open('boot.json'))['session']
 assert not b['issues'] and not b['observations'] and not b['rare']['faultCount']
 assert all(a['counters'][k]==v for k,v in b['counters'].items() if k.startswith(('csb-','bcs5-')) or 'wait-timeout' in k)
 print(n,b['gt1'],b['phase']['events'][0],b['phase']['events'][-1])
 rows=[list(map(int,l.split())) for l in open(n+'.txt')]
 for m in range(3):
  z=[rows[i:i+32] for i in range(32,len(rows),32) if rows[i][1]==m]
  print(m,len(z),*[round(st.median(t),3) for t in zip(*[[(max(r[7] for r in a)-min(r[6] for r in a))/1e6,(a[0][12]-min(r[6] for r in a))/1e6,(a[0][12]-a[0][4])/1e6] for a in z])])
