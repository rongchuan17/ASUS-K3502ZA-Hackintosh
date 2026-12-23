from pathlib import Path
import struct,json,statistics as st
for p in sorted(Path('.').glob('?C-dual.bin')):
 n=p.name[:2]
 a,b=[json.load(open(n+'-'+k+'.json')) for k in ['before','after']]
 d=list(struct.iter_unpack('<13Q',p.read_bytes()[20:]))
 lo=min(x[0] for x in d)/1000;hi=max(x[8] for x in d)/1000
 print(n)
 valid=True
 for k,field,index,cap in [('trace','intervals_us',1,512),('phase','events',0,1024)]:
  x,y=a[k],b[k];delta=y['count']-x['count']
  times=[r[index] for r in y[field] if r[index]>x['snapshot_ns']/1000]
  print(k,delta,len(times),round((lo-min(times))/1000,3))
  valid &= len(times)==min(delta,cap) and (delta<=cap or min(times)<lo-50000) and x['snapshot_ns']/1000<lo<hi<y['snapshot_ns']/1000
 if not valid:
  print('insufficient coverage');continue
 for e in ('rcs','ccs','bcs'):
  waits=[end for _,end,k,sat in b['trace']['intervals_us'] if k==e and not sat and lo<=end<=hi]
  matches=[[r for r in b['phase']['events'] if r[3]==e and abs(r[0]-t)<=200 and r[4] and not r[5] and r[1]<16383 and r[2]<4095] for t in waits]
  rows=[m[0] for m in matches if len(m)==1]
  print(e,len(waits),len(rows),st.median(r[1] for r in rows) if rows else None,max((r[2] for r in rows),default=None))
