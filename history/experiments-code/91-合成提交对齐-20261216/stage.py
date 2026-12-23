from pathlib import Path
import struct,collections,statistics as st
results=collections.defaultdict(list)
for p in sorted(Path('.').glob('?C-dual.bin')):
 x=list(struct.iter_unpack('<13Q',p.read_bytes()[20:]))
 assert len(x)==1600
 log=p.with_suffix('.log').read_text()
 assert 'TIMING invalid=0 compute_start_before_render_end=0' in log and 'errors=0 wrong=0' in log
 qs=collections.defaultdict(set)
 w=p.with_name(p.name[:2]+'.ws').read_text().splitlines()
 assert w[-1].startswith('END ')
 for line in w:
  if line.startswith('Q '):
   _,_,idx,t,_=line.split();qs[idx].add(int(t))
 ts=sorted(max(qs.values(),key=len))
 spans=sorted((r[g],r[g+1],r[k],r[k+1],g) for r in x for g,k in [(4,9),(6,11)])
 last=0
 for i,(s,e,*_) in enumerate(spans):
  a=last;last=max(last,e)
  if not a or s-a<=3e6:continue
  v=[t for t in ts if a<=t<s]
  if len(v)!=1:
   results['unmatched'].append((s-a,));continue
  t=v[0]
  ready=lambda stamp:[z for z in spans[i:] if z[3]<=stamp<z[0]]
  tags=set(z[4] for z in ready(t))
  results['>5' if s-a>5e6 else '3-5'].append(((s-a)/1e6,(t-a)/1e6,(s-t)/1e6,len(ready(t)),len(ready((s+a)//2)),int(len(tags)==2)))
for k,v in results.items():
 print(k,len(v))
 if k!='unmatched':
  print('median gap,pre,post,readySubmit,readyMid,both',*[round(st.median(t),3) for t in zip(*v)])
  print('ready before WS',sum(x[3]>0 for x in v),'ready mid',sum(x[4]>0 for x in v),'both before WS',sum(x[5] for x in v))
