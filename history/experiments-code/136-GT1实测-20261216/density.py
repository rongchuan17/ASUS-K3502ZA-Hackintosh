from pathlib import Path
import json,collections,statistics as st
for base,names in [(next(Path('..').glob('132-*')),'abc'),(Path('.'),'def')]:
 for n in names:
  d=json.load(open(base/(n+'-after.json')))
  v=sorted(set(round(float(l.split()[5])*1e6) for l in open(base/(n+'.panel')) if float(l.split()[5])>0))
  q=d['choices']['rows']; waits=d['trace']['intervals_us']
  lo=max(v[0]+50000,q[0][1]+50000,waits[0][1]+50000);hi=min(v[-1]-26000,q[-1][1]-50000)
  print(n,'Q5 repeats',len(d['choices']['repeats']))
  for off in (-4,-1,0,3):
   groups=collections.defaultdict(list)
   for a,b in zip(v,v[1:]):
    if not lo<a<hi:continue
    s=a+8333*off
    rows=[z for z in q if s<=z[1]<s+8333]
    count=sum(z[2]==2 for z in rows)
    groups[count>=5].append(b-a>12500)
   print(n,off,*[(sum(groups[x]),len(groups[x])) for x in (True,False)])
