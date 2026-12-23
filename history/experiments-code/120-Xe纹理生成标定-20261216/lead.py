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
  if t<min(r[1] for r in d['trace']['intervals_us'])+50000 or t>d['trace']['snapshot_ns']/1e3-50000:continue
  features=[]
  for eng in ('ccs','rcs','bcs'):
   for shift in (-33000,0,33000):
    v0=t+shift
    features.append(max([v0-x for x,y,k,sat in d['trace']['intervals_us'] if not sat and k==eng and x<v0<y]+[0]))
  results.append((u-t,h-g,*features))
 for long in (False,True):
  rows=[r for r in results if (r[0]>12500)==long]
  print(n,long,len(rows),*[sum(x>0 for x in v) for v in list(zip(*rows))[2:]])
 for age in (0,1000,3000):
  for state in (True,False):
   sub=[r for r in results if (r[3]>age)==state]
   if sub: print('ccs',age,state,len(sub),round(st.median(x[0] for x in sub)),sum(x[0]>12500 for x in sub))
