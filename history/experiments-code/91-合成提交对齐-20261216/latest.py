from pathlib import Path
import struct,statistics as st,bisect,collections
def get(p):
 raw=p.read_bytes()
 xs=list(struct.iter_unpack('<13Q' if struct.unpack_from('<I',raw,8)[0]==104 else '<9Q',raw[20:]))
 assert len(xs)==1600
 ticks=[float(t.split()[1])*1e9 for t in p.with_name(p.name[:2]+'.err').read_text().splitlines() if t.startswith('T ')]
 q=collections.defaultdict(set)
 for l in p.with_name(p.name[:2]+'.ws').read_text().splitlines():
  if l.startswith('Q '):
   _,_,idx,t,_=l.split()
   q[idx].add(int(t))
 ts=sorted(max(q.values(),key=len))
 spans=sorted((x[g],x[g+1]) for x in xs for g in (4,6))
 first,last=spans[0][0],max(b for a,b in spans)
 end=0
 for s,e in spans:
  a=end;end=max(end,e)
  if not a or s-a<=3e6:continue
  i=bisect.bisect_right(ticks,a)-1
  if i<4 or i+5>=len(ticks):continue
  offsets=[ticks[i+j]-ticks[i] for j in range(-4,5)]
  if a+offsets[0]<first or s+offsets[-1]>last:continue
  if any(not 7e6<b-a<10e6 for a,b in zip(ticks[i-4:i+5],ticks[i-3:i+6])):continue
  yield (s-a)/1e6,[int(bisect.bisect_left(ts,s+off)>bisect.bisect_left(ts,a+off)) for off in offsets]
groups=[91]
for i in groups+[0]:
 samples=[r for k in ([i] if i else groups) for p in next(Path('..').glob(str(k)+'-*')).glob('?C-dual.bin') for r in get(p)]
 for lo,hi in [(3,5),(5,100)]:
  z=[y for x,y in samples if lo<x<=hi]
  print(i,lo,len(z),*[round(st.mean(t)*100,1) for t in zip(*z)])
