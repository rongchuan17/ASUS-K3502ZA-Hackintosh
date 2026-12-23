import json,collections,statistics as st,sys,bisect
from pathlib import Path
def fmt(v):
 if not v:return []
 return [round(a) for a in (min(v),st.median(v),sorted(v)[int(len(v)*.95)],max(v))]
for path in sys.argv[1:]:
 p=Path(path);d=json.loads(p.with_suffix('.json').read_text())
 assert not d['issues']
 q=collections.defaultdict(list)
 for l in p.read_text().splitlines():
  if l.startswith('R '):
   _,a,b,k,t,g=l.split()
   q[k].append(tuple(int(z)/1000 for z in (a,b,t,g)))
 r=max(q.values(),key=lambda v:len(set(x[2] for x in v)))
 ts=sorted(set(o[2] for o in r));obs=[o[0] for o in r]
 phase=d['phase']['events'];wait=d['trace']['intervals_us']
 lo=max(obs[0],phase[0][0],min(v[1] for v in wait))+25000
 hi=min(obs[-1],d['trace']['snapshot_ns']/1e3,d['phase']['snapshot_ns']/1e3)-25000
 print(p.name,'covered ms',round((hi-lo)/1000),'q',len(ts))
 spans={e:[(a,b) for a,b,k,s in wait if not s and e==k and lo<a<b<hi] for e in ('rcs','ccs','bcs')}
 for e,v in spans.items():
  print(e,len(v),fmt([b-a for a,b in v]),'fraction',round(sum(b-a for a,b in v)/(hi-lo),3))
  for k,u in spans.items():
   if k==e or not v:continue
   print('vs',k,[(s,round(sum(max(0,min(b+s,y)-max(a+s,x)) for a,b in v for x,y in u)/sum(b-a for a,b in v),3)) for s in (-25000,0,25000)])
  ages=[age for t,age,c,k,ok,new in phase if k==e and ok and not new and lo<t<hi]
  print('ages',len(ages),fmt(ages),'sat',ages.count(16383))
 rows=[]
 for a,b in zip(ts,ts[1:]):
  if not lo<a<b<hi:continue
  i=bisect.bisect_left(obs,a)-1;j=bisect.bisect_right(obs,b)
  if max(r[m+1][1]-r[m][0] for m in range(i,j))>3000:continue
  rows.append((b-a,*[sum(max(0,min(a+8333,y)-max(a,x)) for x,y in u) for u in spans.values()]))
 print('interval',len(rows),fmt([r[0] for r in rows]))
 for long in [False,True]:
  vals=[r for r in rows if (r[0]>12500)==long]
  print('long',long,len(vals),*[round(st.mean(v)) for v in zip(*vals)])
