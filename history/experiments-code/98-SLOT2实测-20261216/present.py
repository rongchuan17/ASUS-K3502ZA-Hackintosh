import struct,statistics as st
from pathlib import Path
for n in [89,91,95]:
 groups=[[],[]]
 for p in sorted(next(Path('..').glob(str(n)+'-*')).glob('?C-dual.bin')):
  raw=p.read_bytes()
  assert struct.unpack_from('<I',raw,8)[0]==104
  data=list(struct.iter_unpack('<13Q',raw[20:]))
  a,b=min(x[0] for x in data),max(x[8] for x in data)
  rows=[list(map(float,l.split())) for l in p.with_name(p.name[:2]+'.txt').read_text().splitlines()]
  shown=[(i,r) for i,r in enumerate(rows) if a<=r[5]*1e9<=b]
  for (i,x),(j,y) in zip(shown,shown[1:]):
   gap=1000*(y[5]-x[5])
   assert gap>=0
   if not gap:continue
   # Pairwise differences telescope across stages of the displayed frames.
   v=[1000*(y[k]-x[k]) for k in [0,1,7,2,3,4,5]]
   diff=[v[0]-8.333]+[r-l for l,r in zip(v,v[1:])]
   assert abs(sum(diff)+8.333-gap)<1e-6
   groups[gap>12.5].append([gap,j-i,*diff,1000*(y[4]-y[3]),1000*(y[5]-y[4])])
 for g in groups:
  if g:print(n,len(g),'mean',*[round(st.mean(x),3) for x in zip(*g)],'median',*[round(st.median(x),3) for x in zip(*g)])
