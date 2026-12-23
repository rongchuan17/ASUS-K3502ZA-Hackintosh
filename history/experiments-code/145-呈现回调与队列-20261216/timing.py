from pathlib import Path
from collections import defaultdict
from statistics import median
for ver,names in [(132,'abc'),(136,'def'),(144,'cd')]:
 root=next(Path('..').glob(str(ver)+'-*'))
 g=defaultdict(list)
 for n in names:
  p=[list(map(float,r.split())) for r in open(root/(n+'.panel'))]
  ticks=[float(l.split()[1]) for l in open(root/(n+'.display')) if l.startswith('T ')]
  assert all(r[6]==4 for r in p)
  for i in range(6,len(p)-5):
   a,b=p[i:i+2]
   if not 0<a[5]<b[5] or b[5]+.01>ticks[-1]:continue
   t=a[5];expected=t+.008333
   near=min(abs(k-expected) for k in ticks)
   z=[b[5]-t,t-b[10],near,a[11]-t,b[11]-b[5]]
   for j in [1,2,3,4]:
    r=p[i+j]
    z.extend([r[0]-t,r[1]-r[0],r[7]-r[1],r[7]-t,r[2]-r[7],r[10]-r[2]])
   g[z[0]>.0125].append([v*1000 for v in z])
 for k,v in sorted(g.items()):
  print(ver,k,len(v),'tick>2ms',sum(r[2]>2 for r in v),'release>8ms',sum(r[3]>8 for r in v))
  print(*[round(median(t),2) for t in zip(*v)])
