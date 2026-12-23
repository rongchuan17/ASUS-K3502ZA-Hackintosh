from pathlib import Path
from statistics import median
groups={}
for ver,names in [(141,['h0','h1']),(145,['f0','f1']),(146,['b0','b1','x0','x1'])]:
 for n in names:
  root=next(Path('..').glob(str(ver)+'-*'))
  rows=[list(map(int,l.split())) for l in open(root/(n+'.txt'))]
  assert len(rows)==416
  for i in range(1,13):
   a=rows[i*32:i*32+32];start=min(r[6] for r in a)
   first=min(r[8] for r in a)
   assert start<=first<=a[0][12]
   k=(ver,n[0])
   groups.setdefault(k,[]).append(((first-start)/1e6,(a[0][12]-start)/1e6))
for k,g in groups.items():
 print(k,len(g),round(median(a for a,b in g),3),sum(a>1 for a,b in g),sum(b>5 for a,b in g),sum(a>1 and b>5 for a,b in g))
