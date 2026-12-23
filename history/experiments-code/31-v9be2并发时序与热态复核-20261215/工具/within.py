"""Compare high and low RCS seconds within the same round (descriptive only)."""
from context import *
from verify423 import data
from bisect import bisect_left
import collections
d=out/'reference';result=[];statsrows=[]
for trial in data(d/'audit.csv'):
 tag=trial['tag'];frames=rows(d/(tag+'.csv'))
 p=[r for r in frames if r['presented_t']>0]
 ts=[y['presented_t'] for y in p]
 check(all(u<=v for u,v in zip(ts,ts[1:])),'order')
 ws=sorted(x['done_mach_s'] for x in rows(d/(tag+'.worker.csv'))) if trial['load']=='heavy' else []
 samples=readmeter.read(d/(tag+'.jsonl'))
 part=[]
 for a,b in zip(samples,samples[1:]):
  u,v=a['t'],b['t']
  if not ts[0]<=u<v<=ts[-1] or abs(v-u-1)>.1:continue
  z=readmeter.report([a,b])
  i,j=bisect_left(ts,u),bisect_left(ts,v)
  frame=p[i:j];actual=[y for y in range(max(1,i),j)]
  if not actual:continue
  fits=sum(abs((ts[y]-ts[y-1])-1/60)<=.0022 for y in actual)
  long=[x for x in frame if x['host_to_present_ms']>45]
  late=[x for x in long if x['presented_t']-max(x['gpu_end_t'],x['final_present_at_t'])>=1/60]
  skips=sum(y['skipped_slots'] for y in frame)
  q=[x['pre_gpu_ms'] for x in frame if x['pre_gpu_ms']>=0]
  work=bisect_left(ws,v)-bisect_left(ws,u)
  rec=dict(tag=tag,t=u,seconds=round(v-u,6),**{k:z[k] for k in ['rcs','ccs','bcs','ia','gt','pkg']},temp=b['temp'],blocks=z['sched']['rcs-single-el-blocks'],active=z['codex'],ws=z['ws'],shown=len(frame),pairs=len(actual),hits=fits,skips=int(skips),long=len(long),late=len(late),worker=work,queueMedian=round(stats.median(q),3) if q else None)
  part.append(rec);result.append(rec)
 check(len(part)>=20,'sample count')
 ordered=sorted(part,key=lambda x:x['rcs']);n=len(part)//3
 for bucket,s in [('low',ordered[:n]),('high',ordered[-n:])]:
  elapsed=sum(x['seconds'] for x in s)
  rec=dict(tag=tag,valid=trial['valid'],version=trial['version'],load=trial['load'],bucket=bucket,n=n)
  for k in ['rcs','bcs','blocks','temp','ia','gt','pkg','queueMedian']:rec[k]=round(stats.mean(x[k] for x in s),3)
  for k in ['shown','hits','late','worker','skips']:rec[k]=round(sum(x[k] for x in s)/elapsed,2)
  rec['pct']=round(100*sum(x['hits'] for x in s)/sum(x['pairs'] for x in s),2)
  statsrows.append(rec)
table(d/'seconds.csv',result);table(d/'within.csv',statsrows)
for k in ['low','high']:
 h=[x for x in statsrows if x['load']=='heavy' and x['bucket']==k]
 print(k,len(h),{key:round(stats.mean(x[key] for x in h),2) for key in ['rcs','blocks','temp','ia','gt','pkg','shown','hits','worker','late','pct','queueMedian']})
print('rounds',len(statsrows)//2,'intervals',len(result))
