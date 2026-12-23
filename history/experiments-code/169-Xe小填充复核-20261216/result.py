from pathlib import Path
import sys,json,statistics as st,collections
g=collections.defaultdict(list)
for n in sys.argv[1:]:
 v=[list(map(int,l.split())) for l in open(n+'.txt')]
 assert len(v)==20 and [r[0] for r in v]==list(range(20))
 assert not json.load(open(n+'-after.json'))['issues']
 print(n,'first',v[0],'hits misses',sum(r[5] for r in v),sum(r[6] for r in v))
 for t,size,color,enc,total,h,m in v:
  if t>=5:g[size,color,n[0]].append((enc/1e6,total/1e6,h,m))
for k,L in sorted(g.items()):
 print(k,len(L),*[round(st.median(c),4) for c in zip(*L)])
