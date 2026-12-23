from collections import defaultdict,Counter
from pathlib import Path
import struct
buckets=defaultdict(Counter)
for p in sorted(Path('.').glob('?C-dual.bin')):
 data=list(struct.iter_unpack('<13Q',p.read_bytes()[20:]))
 spans=sorted((x[g],x[g+1],x[k],x[k+1],x[c],x[c+1],g) for x in data for g,k,c in [(4,9,0),(6,11,2)])
 last=0
 for i,(s,e,*_) in enumerate(spans):
  if i and s-last>1000000:
   mid=(s+last)//2
   pending=[z for z in spans[i:] if z[4]<=mid]
   ready=[z for z in pending if z[3]<=mid]
   assert len(ready)<=8
   stage='ready' if ready else 'kernel' if any(z[2]<=mid for z in pending) else 'returned' if any(z[5]<=mid for z in pending) else 'commit' if pending else 'none'
   b=buckets['1-3' if s-last<=3000000 else '3-5' if s-last<=5000000 else '>5']
   b[stage]+=1
   if ready:
    b['both' if len(set(z[-1] for z in ready))==2 else 'R' if ready[0][-1]==4 else 'C']+=1
    if len(ready)==8:b['all8']+=1
  last=max(last,e)
for k,b in buckets.items():print(k,b)
