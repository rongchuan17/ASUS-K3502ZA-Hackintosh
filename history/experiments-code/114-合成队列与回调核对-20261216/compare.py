import json,collections,statistics as st,struct
from pathlib import Path
def fmt(v):
 return [round(x,2) for x in [st.median(v),sorted(v)[int(.95*len(v))]]] if v else []
allrows=[]
for group in [109,111,113]:
 for p in sorted(next(Path('..').glob(str(group)+'-*')).glob('?C-dual.bin')):
  n=p.name[:2];b=json.loads(p.with_name(n+'-after.json').read_text())
  q=collections.defaultdict(list)
  for line in p.with_name(n+'.ws').read_text().splitlines():
   if line.startswith('Q '):
    _,obs,k,t,g=line.split()
    q[k].append((int(t)/1000,int(g)/1000,int(obs)/1000))
  v=max(q.values(),key=lambda r:len(set(x[0] for x in r)))
  d=list(struct.iter_unpack('<13Q',p.read_bytes()[20:]))
  lo=min(x[0] for x in d)/1000;hi=max(x[8] for x in d)/1000
  ev=b['phase']['events'];wa=b['trace']['intervals_us']
  left=max(v[0][2],min(r[1] for r in wa),ev[0][0])+20000
  right=min(v[-1][2],b['phase']['snapshot_ns']/1000,b['trace']['snapshot_ns']/1000)-20000
  times=sorted(set(x[0] for x in v))
  durations=collections.defaultdict(list)
  for (t,g,o),(u,h,z) in zip(v,v[1:]):
   if t==u and h>g:durations[t].append(h-g)
  rows=[]
  for x,y,k,sat in wa:
   if sat or k!='rcs' or not left<x<y<right:continue
   ms=[e for e in ev if abs(e[0]-y)<=200 and e[3]==k and e[4] and not e[5] and e[1]<16383 and e[2]<4095]
   if len(ms)!=1:continue
   end,age,cost=ms[0][:3];start=end-age
   t=min(times,key=lambda t:abs(t-start))
   shift=[min(abs(u-start-offset) for u in times)<=100 for offset in (-4000,0,4000)]
   shift.extend(min(abs(u-start-offset) for u in times)<=w for w in (250,1000) for offset in (-4000,0,4000))
   gs=durations[t]
   rows.append((lo<=y<=hi,shift,start-t,age,cost,gs[0] if len(gs)==1 else None))
  allrows+=rows
  print(group,n,'covered ms',round((right-left)/1000),'paired',len(rows),'close',sum(r[1][1] for r in rows))
for title,rs in [('all',allrows),('load',[r for r in allrows if r[0]]),('outside',[r for r in allrows if not r[0]])]:
 print(title,len(rs),'near shifted',list(map(sum,zip(*(r[1] for r in rs)))))
 hit=[r for r in rs if r[1][1]]
 both=[r for r in hit if r[5]!=None]
 print('offset',fmt([r[2] for r in hit]),'age',fmt([r[3] for r in hit]),'cost',fmt([r[4] for r in hit]),'same stamp increment',len(both),fmt([r[5] for r in both]),'abs error',fmt([abs(r[3]-r[5]) for r in both]),'within100',sum(abs(r[3]-r[5])<=100 for r in both))
for title,rs in [('all',allrows),('load',[r for r in allrows if r[0]])]:
 print(title,collections.Counter(round(r[2]/50)*50 for r in rs).most_common(12))
 for low,high in [(-2000,-250),(-250,0),(0,250),(250,2000)]:
  h=[r for r in rs if low<=r[2]<high and r[5]!=None]
  print(low,high,len(h),fmt([r[2] for r in h]),fmt([r[5]-r[3] for r in h]))
