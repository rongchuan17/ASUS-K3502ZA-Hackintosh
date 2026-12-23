import sys,json,statistics as st,bisect
from pathlib import Path
for n in sys.argv[1:]:
 d=json.load(open(n+'.json'));p=d['phase']['events']
 lines=Path(n+'.ws').read_text().splitlines()
 reads=[(int(l.split()[1])/1e3,int(l.split()[2])/1e3) for l in lines if l.startswith('R ') and l.split()[3]=='0']
 v=[tuple(int(a)/1e3 for a in [o,t,g]) for l in lines if l.startswith('Q ') for _,o,k,t,g in [l.split()] if k=='0']
 results=[];skipped=0
 for (o,t,g),(u,w,h) in zip(v,v[1:]):
  if t!=w or h<=g or t<p[0][0]+25000:continue
  if max([b-c for (c,_),(_,b) in zip(reads,reads[1:]) if o<=b and c<=u]+[0])>3500:skipped+=1;continue
  x=[r[0] for r in p if r[3]=='rcs' and r[4] and not r[5] and r[1]>8333 and -200< u-r[0]<3500 and (r[1]==16383 or abs(r[0]-r[1]-t)<250)]
  co=[r[0] for r in p if r[3]=='ccs' and r[4] and not r[5]]
  results.append((u-t,h-g,len(x)==1,*[len(x)==1 and any(abs(x[0]-y-offset)<=200 for y in co) for offset in (-4000,0,4000)]))
 for long in (False,True):
  rows=[r for r in results if (r[0]>12500)==long]
  print(n,long,len(rows),'skipped',skipped,*[round(st.median(v)) if k<2 else sum(v) for k,v in enumerate(zip(*rows))])
