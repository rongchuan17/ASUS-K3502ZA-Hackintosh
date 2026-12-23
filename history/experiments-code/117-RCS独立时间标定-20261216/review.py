from pathlib import Path
import struct,statistics as st
for g in [86,89,91,95,101,104,106,109,111,113]:
 rows=[]
 for p in sorted(next(Path('..').glob(str(g)+'-*')).glob('?C-dual.bin')):
  d=list(struct.iter_unpack('<13Q',p.read_bytes()[20:]))
  if not d:continue
  spans=sorted((x[j],x[j+1],i,j) for i,x in enumerate(d) for j in (4,6))
  last=0
  for s,e,i,j in spans:
   if last and s-last>5000000:
    mid=(s+last)//2
    unresolved=sum(x[7]<=mid<x[8] for x in d)
    pre=sum(x[5]<=mid<x[2] for x in d)
    inqueue=sum(x[10]<=mid<x[4] or x[12]<=mid<x[6] for x in d)
    rows.append((s-last,unresolved,pre,inqueue))
   last=max(last,e)
 print(g,len(rows),*[sum(bool(x[k]) for x in rows) for k in (1,2,3)],sum(not any(x[1:]) for x in rows))
