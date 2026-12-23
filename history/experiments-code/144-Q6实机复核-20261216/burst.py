import json,collections,statistics as st
for name in ['c','d']:
 d=json.load(open(name+'-after.json'));q=d['q6']['rows']
 v=sorted(set(round(float(l.split()[5])*1e6) for l in open(name+'.panel') if float(l.split()[5])>0))
 for offset in [-2,-1,0,1]:
  g=collections.defaultdict(list)
  for a,b in zip(v,v[1:]):
   if not q[0][1]+16666<a<q[-1][1]-16666:continue
   lo=a+offset*8333
   z=[x for x in q if lo<=x[1]<lo+8333 and x[3]==12]
   g[len(z)>=5].append((b-a>12500,len(z),sum(x[4]=='empty' for x in z)))
  print(name,offset,*[(k,len(t),*[sum(col) for col in zip(*t)]) for k,t in sorted(g.items())])
