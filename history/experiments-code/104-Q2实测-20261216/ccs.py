import struct,json,collections,statistics as st
from pathlib import Path
for p in sorted(Path('.').glob('?C-dual.bin')):
 h=p.name[:2]
 a,b=[json.load(open(h+'-'+s+'.json')) for s in ('before','after')]
 assert a['session']==b['session'] and not a['issues'] and not b['issues']
 d=list(struct.iter_unpack('<13Q',p.read_bytes()[20:]))
 assert len(d)==1600
 lo=min(x[0] for x in d);hi=max(x[8] for x in d)
 tr=b['trace'];ev=[(x*1000,y*1000,k) for x,y,k,z in tr['intervals_us'] if not z]
 assert a['trace']['snapshot_ns']<lo<hi<tr['snapshot_ns'] and min(x for x,y,k in ev)<lo
 print(h,'events',tr['count']-a['trace']['count'],'failures',*[tr[k]-a['trace'][k] for k in ('null_pmap','invalid_page','reverse_mismatch')])
 q=collections.defaultdict(set)
 for l in open(h+'.ws'):
  if l.startswith('Q '):
   _,_,k,t,g=l.split();q[k].add(int(t))
 ts=sorted(max(q.values(),key=len))
 spans=sorted((x[g],x[g+1]) for x in d for g in (4,6))
 gaps=[];end=0
 for s,e in spans:
  if end and s-end>3e6:gaps.append((end,s))
  end=max(end,e)
 fmt=lambda x: round(x/1e6,3)
 for k in ['rcs','ccs','bcs']:
  v=[(x,y) for x,y,j in ev if j==k and x<hi and y>lo]
  print(k,len(v),'coverage',round(sum(min(hi,y)-max(lo,x) for x,y in v)/(hi-lo),3))
  if k=='ccs':
   for l,r in gaps:
    x,y=max(v,key=lambda z:min(z[1],r)-max(z[0],l),default=(0,0))
    row=[fmt(r-l),[fmt(t-l) for t in ts if l<=t<r]]
    if min(y,r)>max(l,x):row.extend([fmt(x-l),fmt(y-r),round((min(y,r)-max(l,x))/(r-l),3)])
    print(*row)
   for shift in [-16666,-8333,-4000,0,4000,8333,16666]:
    matches=[max([0]+[min(y,r+shift*1000)-max(x,l+shift*1000) for x,y in v])/(r-l) for l,r in gaps if lo<=l+shift*1000 and r+shift*1000<=hi]
    if matches:print('shift',shift,len(matches),round(st.mean(matches),3),sum(z>=.5 for z in matches))
