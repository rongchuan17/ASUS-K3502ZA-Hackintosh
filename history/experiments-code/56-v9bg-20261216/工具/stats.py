from pathlib import Path
import struct,statistics as st, math,re
d=Path('证据/sustained')
def stats(x):
 x=sorted(x)
 return ' '.join(f'{x[math.ceil(len(x)*p)-1]/1e6:.2f}' for p in [.5,.95,.99,1])
for v in 'AB':
 frames=[]; work=[]; hits=0; elapsed=0; nt=0; commits=[]; tmo=0
 for p in sorted(d.glob('?'+v+'frames.bin')):
  a=struct.unpack('<421Q',p.read_bytes())
  q=p.with_name(p.name.replace('frames','eight'))
  r=list(struct.iter_unpack('<6Q',q.read_bytes()))
  assert len(r)==1440
  start=max(min(x[0] for x in r[j:j+180]) for j in range(0,len(r),180))
  end=min(max(x[3] for x in r[j:j+180]) for j in range(0,len(r),180))
  t=a[-1]; n=0;h=0
  for w,dt in zip(a[:210],a[210:420]):
   if start<=t and t+dt<=end:
    frames.append(dt);work.append(w);n+=1;h+=int(w<=8333333 and dt<=10533333)
   t+=dt
  hits+=h
  commits.extend(y for x in r for y in (x[1]-x[0],x[3]-x[2]))
  log=q.with_suffix('.log').read_text()
  elapsed+=float(re.search('elapsed_ms=([0-9.]+)',log)[1]);nt+=len(r)
  tmo+=int(re.search(r' tmo=(\d+)',log)[1])
  print(p.name,'within eight queues',h,n)
 if frames:print(v,'fps proxy hits',hits,len(frames),'interval',stats(frames),'work',stats(work),'over50',sum(x>50000000 for x in frames),'rate',round(nt*1000/elapsed,2),'commit',stats(commits),'timeout',tmo)
