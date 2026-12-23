import json,collections
for n in ['mix0','mix1']:
 d=json.load(open(n+'-after.json'));q=d['choices']['rows']
 r=[list(map(int,l.split())) for l in open(n+'.txt')]
 print(n,q[0][1],r[0][1]/1e3,q[-1][1],r[-1][-1]/1e3)
 c=collections.Counter((x[2],x[3]) for x in q if any(a[1]/1000<=x[1]<=a[7]/1000 for a in r))
 print(c)
 for a in r[:3]:
  t=a[1]/1e3
  print(a[0],[(round(x[1]-t),x[3],x[4]) for x in q if t<=x[1]<=a[7]/1000][:25])
