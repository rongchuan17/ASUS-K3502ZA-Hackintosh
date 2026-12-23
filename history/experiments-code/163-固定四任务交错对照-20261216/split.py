from dualstats import *
from statistics import median
for k in sorted(data):
 v=[]
 for name in sys.argv[1:]:
  r=[list(map(int,l.split())) for l in open(name+'.txt')]
  for i in range(1,21):
   x=[a for a in r if a[0]==i];a=x[0]
   if (1<<a[1])!=k:continue
   p=(i%4 in (2,3))!=bool(int(name[-1]))
   v.append((i,p,(a[15]-a[4])/1e6,(a[12]-a[15])/1e6,data[k][i,p][2],data[k][i,p][1]))
 pairs=[(a,b) for a in v for b in v if a[0]==b[0] and not a[1] and b[1]]
 print(k,'delta serial minus parallel',*[round(median(a[j]-b[j] for a,b in pairs),4) for j in (2,3,5)],'launch wins',sum(b[3]<a[3] for a,b in pairs),'overlaps',sum(b[4]>0 for a,b in pairs))
