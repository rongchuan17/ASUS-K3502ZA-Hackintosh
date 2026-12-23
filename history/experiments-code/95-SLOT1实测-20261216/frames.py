from pathlib import Path
import struct,statistics as st
for n in (89,95):
 for p in sorted(next(Path('..').glob(str(n)+'-*')).glob('?C-dual.bin')):
  d=list(struct.iter_unpack('<13Q',p.read_bytes()[20:]))
  a,b=min(x[0] for x in d),max(x[8] for x in d)
  rows=[list(map(float,l.split())) for l in p.with_name(p.name[:2]+'.txt').read_text().splitlines()]
  assert all(t[6]==4 for t in rows)
  times=list(dict.fromkeys(t[5] for t in rows if a<=t[5]*1e9<=b))
  gaps=[(y-x)*1000 for x,y in zip(times,times[1:])]
  assert min(gaps)>0
  print(n,p.name,len(gaps),sum(x>12.5 for x in gaps),round(st.median(gaps),3),round(max(gaps),3))
