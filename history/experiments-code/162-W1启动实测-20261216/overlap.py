import sys,statistics as st
from pathlib import Path
from collections import defaultdict
g=defaultdict(list)
def length(p):
 end=0;total=0
 for a,b in sorted(p):
  assert 0<a<=b
  total+=max(0,b-max(end,a));end=max(end,b)
 return total
for path in sys.argv[1:]:
 rows=[list(map(int,l.split())) for l in open(path)]
 assert len(rows)==212
 for i in range(1,13):
  r=[x for x in rows if x[0]==i];k=1<<r[0][1]
  assert [x[2] for x in r]==list(range(0,32,k))
  a,b=[[(x[13],x[14]) for x in r if (x[2]>=16)==j] for j in [False,True]]
  ov=length(a)+length(b)-length(a+b)
  assert 0<=ov<=min(length(a),length(b))
  t=r[0]; times=[t[15]-t[4],max(x[7] for x in r)-t[15],max(x[7]-x[6] for x in r),length(a),length(b),ov,t[12]-max(x[7] for x in r),t[12]-t[4]]
  g[k].append([*[x/1e6 for x in times],t[16]])
for k,v in sorted(g.items()):
 print(k,len(v),*[round(st.median(c),4) for c in zip(*v)],'positive',sum(x[5]>0 for x in v))
