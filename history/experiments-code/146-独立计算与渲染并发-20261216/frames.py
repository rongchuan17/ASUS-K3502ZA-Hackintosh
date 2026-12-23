import sys,json,collections,bisect,statistics as st
g=collections.defaultdict(list)
for name in sys.argv[1:]:
 d=json.load(open(name+'-after.json'));q=d['q6']['rows']
 assert not d['issues'] and d['rare']['faultCount']==0
 p=[list(map(float,r.split())) for r in open(name+'.panel')]
 assert all(x[6]==4 for x in p)
 done={round(x[5]*1e6):round(x[10]*1e6) for x in p if x[5]>0}
 v=sorted(done)
 for a,b in zip(v,v[1:]):
  if not q[0][1]+8333<a<b<q[-1][1]:continue
  z=[x for x in q if a-8333<=x[1]<a+8333]
  t=[x for x in z if x[2]!=0]
  r=collections.Counter(x[4] for x in t)
  g[b-a>12500].append((done[b]<=a,len(z)-len(t),len(t),r['empty'],r['no_credit_unprobed'],int(r['no_credit_unprobed']>0),sum(x[6] or 0 for x in z)))
for k,v in g.items():print(k,len(v),*[sum(x) for x in zip(*v)])
