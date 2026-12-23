import struct,statistics as st
from pathlib import Path
for group in [89,91,95,101,104,106,109]:
 for p in sorted(next(Path('..').glob(str(group)+'-*')).glob('?C-dual.bin')):
  data=list(struct.iter_unpack('<13Q',p.read_bytes()[20:]))
  assert len(data)==1600
  rows=[[(x[3]-x[2])/1e6,(x[3]-max(x[2],x[5]))/1e6,(x[11]-x[5])/1e6,(x[8]-x[7])/1e6] for x in data]
  print(group,p.name[:2],*[tuple(round(k,3) for k in [min(z),st.median(z),sorted(z)[1583],max(z),sum(z)/8]) for z in zip(*rows)],sum(x[1]>1 for x in rows))
