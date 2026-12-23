import sys,collections
from pathlib import Path
g=collections.defaultdict(list)
for n in sys.argv[1:]:
 rows=[list(map(int,l.split())) for l in open(n+'.txt')]
 v=sorted(set(round(float(l.split()[5])*1e6) for l in open(n+'.panel') if float(l.split()[5])>0))
 for i in range(1,13):
  x=next(y for y in rows if y[0]==i);t=x[4]/1e3
  for j in [-2,-1,0,1,2]:
   a=t+j*33333;b=a+33333
   if v[0]>a-33333 or v[-1]<b+33333:continue
   misses=sum(a<=s+8333*k<b for s,u in zip(v,v[1:]) for k in range(1,round((u-s)/8333)))
   g[1<<x[1],j].append(misses)
for k,z in sorted(g.items()):print(*k,len(z),sum(z))
