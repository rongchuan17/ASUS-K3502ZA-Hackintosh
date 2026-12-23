from pathlib import Path
import struct,statistics as st,collections,bisect
def samples(p):
 raw=p.read_bytes()
 rows=list(struct.iter_unpack('<13Q' if struct.unpack_from('<I',raw,8)[0]==104 else '<9Q',raw[20:]))
 assert len(rows)==1600
 lo=min(x[0] for x in rows);hi=max(x[8] for x in rows)
 display=[list(map(float,l.split())) for l in p.with_name(p.name[:2]+'.txt').read_text().splitlines()]
 assert all(t[6]==4 for t in display)
 ts=[t[5]*1e9 for t in display if t[5]>0]
 assert all(a<=b for a,b in zip(ts,ts[1:]))
 ts=list(dict.fromkeys(ts))
 assert all(a<b for a,b in zip(ts,ts[1:]))
 d=collections.defaultdict(list)
 for line in p.with_name(p.name[:2]+'.ws').read_text().splitlines():
  if line.startswith('Q '):
   _,_,i,t,g=line.split();d[i].append((int(t),int(g)))
 q=max(d.values(),key=lambda y:len(set(z[0] for z in y)))
 obs=collections.defaultdict(list)
 for (t0,g0),(t,g) in zip(q,q[1:]):
  if t==t0 and g>g0:obs[t].append((g-g0)/1e6)
 for i in range(1,len(ts)):
  a,b=ts[i-1:i+1]
  if a<lo or b>hi:continue
  yield (b-a)/1e6,[(t-a)/1e6 for t in obs if a<=t<b],[(t-a,g[0]) for t,g in obs.items() if len(g)==1 and a-25e6<=t<b+25e6]
for ids in [(81,84,85),(91,)]:
 rows=[v for i in ids for p in next(Path('..').glob(str(i)+'-*')).glob('?C-dual.bin') for v in samples(p)]
 for late in [False,True]:
  subset=[x for x in rows if (x[0]>12.5)==late]
  print(ids,late,len(subset))
  for off in [-16.666,-8.333,0,8.333,16.666]:
   v=[g for gap,_,obs in subset for t,g in obs if off<=t/1e6<off+8.333]
   if v: print(off,len(v),round(st.median(v),3),sum(x>3 for x in v))
