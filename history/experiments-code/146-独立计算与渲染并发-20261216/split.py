from statistics import median
from collections import defaultdict
import json
g=defaultdict(list)
for n in ['b0','x0','x1','b1']:
 rows=[list(map(int,l.split())) for l in open(n+'.txt')]
 q=json.load(open(n+'-after.json'))['q6']['rows']
 for i in range(1,13):
  a=rows[i*32:i*32+32]
  if a[0][1]!=2:continue
  start=min(x[6] for x in a)
  last=max(x[7] for x in a)
  done=a[0][12]
  c,r=[max(x[11] for x in group) for group in [a[:16],a[16:]]]
  after=[(done-last)/1e6,(done-max(c,r))/1e6]
  details=[]
  for group in [a[:16],a[16:]]:
   details.extend([(max(x[j] for x in group)-start)/1e6 for j in [9,10,11]])
  val=[(last-start)/1e6,*after,*details,(done-start)/1e6]
  g[n[0]].append((val,c>r))
  print(n,i,*[round(x,3) for x in val])
for k,v in g.items():print(k,sum(x[1] for x in v),*[round(median(col),3) for col in zip(*(x[0] for x in v))])
