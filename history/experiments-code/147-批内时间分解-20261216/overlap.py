from pathlib import Path
from statistics import median
from collections import defaultdict
def split(a):
 start=min(x[6] for x in a);end=a[0][12]
 assert all(start<=x[6]<=x[7]<=end and x[6]<=x[8]<=x[9]<=end and x[11]<=end for x in a)
 p=sorted(set([end]+[x[i] for x in a for i in [6,7,8,9,11]]))
 z=[0]*8
 for t,u in zip(p,p[1:]):
  mask=sum(1<<e for e in (0,1) if any(x[2]//16==e and x[8]<=t<x[9] for x in a))
  if mask:j=mask
  elif all(x[9]<=t for x in a):j=6 if any(x[11]>t for x in a) else 7
  elif all(x[8]>t for x in a):j=0
  elif any(x[7]<=t<x[8] for x in a):j=4
  else:j=5
  z[j]+=u-t
 assert sum(z)==end-start
 return [v/1e6 for v in [end-start,*z]]
if __name__=='__main__':
 g=defaultdict(list)
 for ver,names in [(141,['h0','h1']),(145,['f0','f1']),(146,['b0','b1','x0','x1'])]:
  root=next(Path('..').glob(str(ver)+'-*'))
  for n in names:
   rows=[list(map(int,l.split())) for l in open(root/(n+'.txt'))]
   for i in range(1,13):
    a=rows[i*32:i*32+32];v=split(a)
    g[v[0]>5].append(v)
    if v[4]>0:print(n,i,a[0][1],*[round(y,6) for y in v])
 for k,w in g.items():
  print(k,len(w),*[round(sum(y)/len(w),3) for y in zip(*w)])
