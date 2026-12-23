from pathlib import Path
import struct,json,statistics as st
groups={'A':[],'B':[]}
for p in sorted(Path('.').glob('?*-dual.bin')):
 name=p.name[:2]
 if not Path(name+'-after.json').exists():continue
 rows=list(struct.iter_unpack('<9Q',p.read_bytes()[20:]))
 start=max(rows[j*800][0] for j in range(8));end=min(rows[(j+1)*800-1][3] for j in range(8))
 z=Path(name+'-frames.bin').read_bytes()
 w=[]
 for i,(a,b,c,d,e,f) in enumerate(struct.iter_unpack('<6Q',z[241*8:])):
  if not start<=a<=d<=end:continue
  assert a<=b<=c<=d and b<=e<=f<=d
  w.append(d-a)
  if d-a>16666666:print(name,'idx',i,'work encode commit tostart span post ms',*[round(x/1e6,3) for x in (d-a,b-a,c-b,e-c,f-e,d-f)])
 groups[name[1]].append(w)
if len(groups['A'])==len(groups['B'])==4:
 n=min(len(x) for g in groups.values() for x in g)
 for v,g in groups.items():
  x=sorted(y for w in g for y in w[:n])
  import math
  print('first',n,'per round',v,'total',len(x),'p50 p95 p99 max',*[round(x[math.ceil(len(x)*q)-1]/1e6,4) for q in (.5,.95,.99,1)],'over16',sum(i>16666666 for i in x))
