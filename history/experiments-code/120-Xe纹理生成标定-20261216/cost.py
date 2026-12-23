import sys,statistics as st,json,collections
from pathlib import Path
for n in sys.argv[1:]:
 p=json.load(open(n+'.json'))['phase']['events']
 v=[tuple(int(a)/1e3 for a in [o,t,g]) for l in Path(n+'.ws').read_text().splitlines() if l.startswith('Q ') for _,o,k,t,g in [l.split()] if k=='0']
 ccs=[t for t,age,c,e,ok,new in p if e=='ccs' and ok and not new]
 rcs=[(t,age) for t,age,c,e,ok,new in p if e=='rcs' and ok and not new]
 records=[]
 for (o,t,g),(u,w,h) in zip(v,v[1:]):
  if t!=w or h<=g or t<p[0][0]+25000:continue
  near=[(x,y) for x,y in rcs if y<16383 and abs(x-y-t)<=250]
  if len(near)!=1:continue
  x,y=near[0]
  records.append((y,h-g,u-x,*[any(abs(r-x-s)<=200 for r in ccs) for s in (-4000,0,4000)]))
 for long in (False,True):
  z=[r for r in records if (r[0]>8333)==long]
  print(n,long,len(z),*[round(st.median(v)) if i<3 else sum(v) for i,v in enumerate(zip(*z))])
 for hit in (False,True):
  z=[r for r in records if r[4]==hit]
  if z:print('hit',hit,len(z),'medians',*[round(st.median(v)) for v in list(zip(*z))[:3]])
