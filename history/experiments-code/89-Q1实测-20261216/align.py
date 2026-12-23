from pathlib import Path
import struct,re,statistics as st
def report(p):
 data=list(struct.iter_unpack('<13Q',p.read_bytes()[20:]))
 assert len(data)==1600
 spans=sorted((x[g],x[g+1],x[k],x[k+1],g) for x in data for g,k in ((4,9),(6,11)))
 y=[list(map(float,t.split())) for t in p.with_name(p.name[:2]+'.txt').read_text().splitlines()]
 last=0;gaps=[]
 for i,(s,e,*_) in enumerate(spans):
  if i and s-last>1e6:
   mid=(s+last)//2
   ready=[z for z in spans[i:] if z[3]<=mid<z[0]]
   gaps.append((last,s,len(ready)))
  last=max(last,e)
 f=[r for r in y if spans[0][0]<=r[5]*1e9<=last]
 frames=[((b[5]-a[5])*1e3, (a[5]-b[4])*1e3, (b[3]-b[2])*1e3, sum(max(0,min(v,b[5]*1e9)-max(u,a[5]*1e9)) for u,v,q in gaps if q>0)/1e6) for a,b in zip(f,f[1:])]
 return frames
for folder in [86,89]:
 rows=[]
 for p in sorted(next(Path('..').glob(str(folder)+'-*')).glob('?C-dual.bin')):
  if p.with_name(p.name[:2]+'.txt').stat().st_size:rows+=report(p)
 for lo,hi in ((0,12.5),(12.5,20),(20,1000)):
  s=[r for r in rows if lo<r[0]<=hi]
  if s:print(folder,lo,hi,len(s),'ready before previous',sum(r[1]>=0 for r in s),'median gap,lead,wait,queuedGap',*[round(st.median(v),3) for v in zip(*s)])
