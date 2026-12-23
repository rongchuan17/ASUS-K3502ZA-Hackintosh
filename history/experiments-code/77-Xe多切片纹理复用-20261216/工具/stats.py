import math,statistics,json
from pathlib import Path
def rows(p):return [list(map(int,l.split())) for l in Path(p).read_text().splitlines()]
def percent(x):
 return [round(sorted(x)[math.ceil(q*len(x))-1],3) for q in (.5,.95,.99,1)]
for test,n in [('first',4),('matrix',120),('pattern',240)]:
 r=rows('证据/'+test+'.log')
 assert len(r)==n and all(t[7]==0 for t in r)
 assert sorted(x[1:7] for x in r if x[0]==25)==sorted(x[1:7] for x in r if x[0]==26)
 print(test,len(r),sum(t[6] for t in r))
 if test=='matrix':
  for k in [1,4,6,8,16]:
   for v in (25,26):
    a=[t for t in r if t[3]==k and t[0]==v]
    print(k,v,len(a),*[statistics.median(x[i] for x in a)/1e3 for i in [-2,-1]])
for v in 'AB':
 dt=0;gaps=[];cnt=0;pixels=0
 for p in sorted(Path('.').glob('?'+v+'.csv')):
  n=p.stem
  for tag in ['before','after']:
   d=json.loads(Path(n+'-'+tag+'.json').read_text())
   assert not d['issues'] and not d['observations'] and d['counters']['bcs5-count']==0
  z=rows(p)
  assert len(z)==1280 and sorted(x[5] for x in z)==list(range(1,1281)) and all(x[0]==(25 if v=='A' else 26) and x[7]==0 for x in z)
  pixels+=sum(x[6] for x in z)
  a,b=[int(x.split()[1])/1e9 for x in p.with_suffix('.timing').read_text().splitlines()]
  r=[list(map(float,l.split())) for l in p.with_suffix('.txt').read_text().splitlines()]
  assert all(x[-1]==4 for x in r) and r[0][0]<a<b<r[-1][5]
  y=[x[5] for x in r if a<=x[5]<=b]
  g=[(j-i)*1e3 for i,j in zip(y,y[1:])]
  assert min(g)>0
  print(n,round(b-a,3),round(1280/(b-a)),len(g),percent(g),sum(t>12.5 for t in g),sum(t>25.1 for t in g),'missing',sum(a<=x[2]<=b and x[5]<=0 for x in r),'encode us',percent([t[8]/1e3 for t in z]))
  dt+=b-a;cnt+=1280;gaps.extend(g)
 if cnt:print('total',v,cnt,pixels,round(cnt/dt,1),len(gaps),percent(gaps),sum(t>12.5 for t in gaps),sum(t>25.1 for t in gaps))
for v in 'AB':
 by=[[],[],[]]
 for p in sorted(Path('.').glob('?'+v+'.csv')):
  a,b=[int(x.split()[1])/1e9 for x in p.with_suffix('.timing').read_text().splitlines()]
  y=[float(l.split()[5]) for l in p.with_suffix('.txt').read_text().splitlines()]
  assert b-a>.7
  for k,(lo,hi) in enumerate([(a-.05,a+.15),(a+.15,a+.7),(a+.15,b)]):
   by[k].extend((j-i)*1e3 for i,j in zip(y,y[1:]) if lo<=i and j<=hi)
  x,y=[json.loads(Path(p.stem+'-'+tag+'.json').read_text())['counters'] for tag in ['before','after']]
  print(p.stem,'delta',*[y[k]-x[k] for k in ['perf-rb-submits-'+m for m in ('rcs','ccs','bcs')]+['rcs-q-no-progress','csb-invalid-bank-guards','bcs5-count']])
 for i,g in enumerate(by):
  print(v,i,len(g),percent(g),sum(x>12.5 for x in g),sum(x>25.1 for x in g))
