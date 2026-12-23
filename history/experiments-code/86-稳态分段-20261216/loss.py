import struct,re
from pathlib import Path
for ids in [(81,),(84,85),(86,)]:
 rows=[]
 for i in ids:
  for p in sorted(next(Path('..').glob(str(i)+'-*')).glob('[4567]C-dual.bin')):
   raw=p.read_bytes()
   sz=struct.unpack_from('<5I',raw)[2]
   assert sz in (72,104)
   data=list(struct.iter_unpack('<%dQ'%(sz//8),raw[20:]))
   assert len(data)==1600
   start=int(re.search('STAGE 401 (.+)',p.with_suffix('.log').read_text())[1])
   end=max(x[8] for x in data)
   last=0;gaps=[]
   for a,b in sorted((x[g],x[g+1]) for x in data for g in (4,6)):
    if last and a>last:gaps.append((a-last)/1e6)
    last=max(b,last)
   alltime=(end-start)/1e6
   rows.append([alltime]+[sum(t for t in gaps if lo<t<=hi) for lo,hi in [(0,1),(1,3),(3,5),(5,1000)]]+[alltime-sum(gaps)])
 print(ids,*[round(sum(r)/len(r),3) for r in zip(*rows)])
