import json,collections,statistics as st
for n in 'cd':
 d=json.load(open(n+'-after.json'))
 q=d['q6']['rows']
 p=[list(map(float,l.split())) for l in open(n+'.panel')]
 times=[x[7]*1e6 for x in p if q[0][1]+5000<x[7]*1e6<q[-1][1]-5000]
 v=sorted(set(round(x[5]*1e6) for x in p if x[5]>0))
 for bit,count in collections.Counter(x[3] for x in q).most_common(6):
  t=[x[1] for x in q if x[3]==bit]
  print(n,bit,count,len(times),[sum(min(abs(y+off-x) for x in t)<250 for y in times) for off in [-4000,0,4000]])
  for flag in [False,True]:
   z=[sum(a-8333<=x<a for x in t) for a,b in zip(v,v[1:]) if (b-a>12500)==flag and q[0][1]+8333<a<b<q[-1][1]]
   print(flag,len(z),round(st.mean(z),2))
