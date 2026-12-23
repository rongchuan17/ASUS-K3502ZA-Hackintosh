from pathlib import Path
import struct,statistics as st,collections
rows=[]
for p in sorted(Path('.').glob('?C-dual.bin')):
 xs=list(struct.iter_unpack('<13Q',p.read_bytes()[20:]))
 q=collections.defaultdict(set)
 for l in p.with_name(p.name[:2]+'.ws').read_text().splitlines():
  if l.startswith('Q '):
   _,_,i,t,_=l.split();q[i].add(int(t))
 stamps=max(q.values(),key=len)
 spans=sorted((x[g],x[g+1],x[k],x[k+1],x[c],x[c+1],j//200) for j,x in enumerate(xs) for g,k,c in ((4,9,0),(6,11,2)))
 end=0
 for i,(s,e,*_) in enumerate(spans):
  a=end;end=max(end,e)
  if not 1e6<s-a<=3e6:continue
  ts=[t for t in stamps if a<=t<s]
  if len(ts)!=1:continue
  t,=ts
  nxt={}
  for z in spans[i:]:
   nxt.setdefault(z[-1],z)
   if len(nxt)==8:break
  if len(nxt)<8:continue
  z=list(nxt.values())
  rows.append((min(v[2]-t for v in z)/1e6,min(v[3]-t for v in z)/1e6,max(v[3]-t for v in z)/1e6,sum(v[4]<=t for v in z),sum(v[5]<=t for v in z),sum(v[2]<=t for v in z),sum(v[3]<=t for v in z),sum(v[3]<s for v in z)))
print(len(rows),'first kernelStart, first kernelEnd, last kernelEnd relative to WS ms, commit started/returned/kernel started/ended at WS, ended before GPU resumes')
for x in zip(*rows):print(*[round(y,4) for y in (min(x),st.median(x),max(x))])
