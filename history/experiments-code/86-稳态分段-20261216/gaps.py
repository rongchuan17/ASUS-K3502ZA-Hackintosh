from pathlib import Path
import struct,re,statistics as st
for p in sorted(Path('.').glob('?C-dual.bin')):
 data=list(struct.iter_unpack('<13Q',p.read_bytes()[20:]))
 spans=sorted((x[g],x[g+1],x[k],x[k+1],x[c],x[c+1]) for x in data for g,k,c in [(4,9,0),(6,11,2)])
 ready=sorted(z[3] for z in spans)
 display=[list(map(float,r.split())) for r in Path(p.name[:2]+'.txt').read_text().splitlines()]
 end=0
 gaps=[]
 import bisect
 for i,(s,e,ks,ke,a,b) in enumerate(spans):
  if i and s-end>1e6:
   mid=(s+end)//2
   queued=sum(z[3]<=mid<z[0] for z in spans[i:])
   hits=sum(end<=row[3]*1e9<=s for row in display)
   gaps.append(((s-end)/1e6,queued,hits))
  end=max(end,e)
 print(p.stem,len(gaps),'sum ms',round(sum(g[0] for g in gaps),2),'queued',sum(g[1]>0 for g in gaps),'display hits',sum(g[2]>0 for g in gaps),'top',[(round(t,2),q,h) for t,q,h in sorted(gaps,reverse=True)[:4]])
