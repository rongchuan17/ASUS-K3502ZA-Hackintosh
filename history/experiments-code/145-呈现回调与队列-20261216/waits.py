import sys,statistics as st,collections
from pathlib import Path
g=collections.defaultdict(list)
for n in sys.argv[1:]:
 rows=[list(map(int,l.split())) for l in open(n+'.txt')]
 logs=[list(map(int,l.split()[1:])) for l in open(n+'.err') if l.startswith('wait ')]
 assert len(logs)==len(rows)==416
 for i in range(1,13):
  a=sorted([r for r in rows if r[0]==i],key=lambda r:r[6])
  for k,x in enumerate(a):
   j,h,w,t,s,d=logs[i*32+k]
   assert (j,h)==(i,k)
   g[x[1],x[2]//16].append([w,t,s,d,(x[7]-x[6])/1000,k])
for k,z in sorted(g.items()):
 print(k,len(z),[sum(x) for x in list(zip(*z))[:4]],collections.Counter(x[5] for x in z if x[0]))
 for flag in [0,1]:
  t=[x[4] for x in z if bool(x[0])==flag]
  if t: print(flag,len(t),round(sum(t)),round(st.median(t),1),round(max(t),1))
