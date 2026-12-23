from pathlib import Path
import struct,collections,statistics as st
for n in (91,101):
 totals=collections.Counter()
 for p in sorted(next(Path('..').glob(str(n)+'-*')).glob('?C-dual.bin')):
  d=list(struct.iter_unpack('<13Q',p.read_bytes()[20:]))
  assert len(d)==1600
  q=collections.defaultdict(list)
  for l in p.with_name(p.name[:2]+'.ws').read_text().splitlines():
   if l.startswith('Q '):
    _,obs,k,t,g=l.split()
    q[k].append((int(t),int(g),int(obs)))
  main=max(q.values(),key=lambda x:len(set(v[0] for v in x)))
  ts=sorted(set(v[0] for v in main))
  spans=sorted((x[g],x[g+1],x[k],x[k+1],j//200,g) for j,x in enumerate(d) for g,k in ((4,9),(6,11)))
  end=0
  for i,(s,e,*_) in enumerate(spans):
   a=end;end=max(e,end)
   if not a or s-a<=3e6:continue
   hits=[x for x in ts if a<=x<s]
   mid=(a+s)//2
   nxt={}
   for z in spans[i:]:
    nxt.setdefault(z[4],z)
    if len(nxt)==8:break
   ready=lambda t:sum(v[3]<=t for v in nxt.values())
   t=hits[0] if len(hits)==1 else None
   ds=[(y[1]-x[1])/1e6 for x,y in zip(main,main[1:]) if x[0]==y[0]==t and y[1]>x[1]]
   totals[(s-a>5e6,len(hits),ready(mid)==8)]+=1
   if n==101:print(round((s-a)/1e6,3),len(hits),round((t-a)/1e6,3) if t else None,ready(t) if t else None,ready(mid),ready(s),[round(v,3) for v in ds])
 print(n,totals)
