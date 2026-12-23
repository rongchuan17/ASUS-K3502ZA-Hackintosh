import json,statistics as st,sys
for n in sys.argv[1:]:
 a,b=[json.load(open(n+'-'+s+'.json')) for s in ['ready','after']]
 r=[list(map(int,l.split())) for l in open(n+'.txt')]
 assert len(r)==264 and not b['issues'] and not b['rare']['faultCount']
 delta=lambda k:b['counters'][k]-a['counters'][k]
 vals=[((v[12]-v[3])/1e6,(v[12]-v[6])/1e6,(v[6]-v[4])/1e6) for v in r[::11]]
 print(n,delta('ctx1-slot-calls'),delta('ctx1-slot-flush-ns')/1e6)
 for name,z in [('all',vals),('steady',vals[1:]),('switch',[v for i,v in enumerate(vals) if r[i*11][1] in [1,2,3]])]:
  print(name,len(z),*[tuple(round(f(col),3) for f in (sum,st.median,max)) for col in zip(*z)])
