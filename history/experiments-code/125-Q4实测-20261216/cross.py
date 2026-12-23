from pathlib import Path
import json,statistics as st
for p in [Path("p0.panel")]+sorted(Path("..").glob("122-*/*.panel")):
 n=str(p.with_suffix(''))
 d=json.load(open(n+'-after.json'))
 assert not d['issues']
 rows=[list(map(int,l.split())) for l in open(n+'.txt')]
 lo,hi=rows[0][1]/1000,rows[-1][7]/1000
 a=[list(map(float,l.split())) for l in open(p)]
 v=sorted(set(round(r[5]*1e6) for r in a if r[5]>0))
 waits=d['trace']['intervals_us']
 assert waits[0][1]<lo-25000<hi+25000<d['trace']['snapshot_ns']/1000
 pairs=[(x,int(y-x>12500)) for x,y in zip(v,v[1:]) if lo<=x<hi]
 print(p.stem,len(pairs),sum(y for x,y in pairs),[len([1 for a,b,k,s in waits if lo<a<hi and k==e]) for e in ['rcs','ccs','bcs']])
 for i in [-2,-1,0,1,2]:
  z=[[],[]]
  for x,y in pairs:
   x+=i*8333
   z[int(any(a<x+8333 and b>x and k=='rcs' and not s for a,b,k,s in waits))].append(y)
  print(i,*[(sum(r),len(r)) for r in z])
