"""Separate pipeline stages for ordered clocks. Keep inconsistent samples in a separate count."""
from context import *
from verify422 import data
def screen():
 d=out/'reference'
 records=[]
 for path in sorted(d.glob('[1-8][AC].csv')):
  r=rows(path)
  shown=[y for y in r if y['presented_t']>0]
  slow=[y for y in shown if y['host_to_present_ms']>45]
  valid=[y for y in slow if y['host_t']<=y['commit_t']<=y['gpu_start_t']<=y['gpu_end_t']<=y['presented_t']]
  counts=[0]*4
  for y in valid:
   times=[y[k] for k in ['host_t','commit_t','gpu_start_t','gpu_end_t','presented_t']]
   steps=[b-a for a,b in zip(times,times[1:])]
   counts[steps.index(max(steps))]+=1
  records.append(dict(tag=path.stem,shown=len(shown),missing=len(r)-len(shown),long=len(slow),invalid=len(slow)-len(valid),cpu=counts[0],queue=counts[1],gpu=counts[2],after=counts[3],post_late=sum(y['presented_t']-max(y['gpu_end_t'],y['final_present_at_t'])>=1/60 for y in valid),ready_late=sum(y['gpu_end_t']<=y['final_present_at_t']-1/120 and y['presented_t']-y['final_present_at_t']>=1/60 for y in valid)))
 check(len(records)==8,'screen')
 table(d/'components.csv',records)
 for arm in 'AC':
  selected=[x for x in records if x['tag'][-1]==arm and int(x['tag'][0])>2]
  print(arm,{k:sum(x[k] for x in selected) for k in records[0] if k!='tag'})
def timeline():
 d=out/'timeline';records=[]; tails=[]
 for summary in data(d/'results.csv'):
  tag=summary['tag']
  r=rows(d/(tag+'.csv'))
  check(len(r)==2880 and int(float(summary['handoffs']))==int(float(summary['cb_expected'])),'count')
  valid=[x for x in r if 0<x['start']<=x['gpuBegin']<=x['gpuFinish']<=x['completed']]
  check(len(valid)>0,'empty')
  item=dict(tag=tag,queues=int(float(summary['bg_queues'])),depth=int(float(summary['depth'])),valid=len(valid),invalid=len(r)-len(valid),tmo=int(float(summary['timeouts'])),commit99=summary['commit99'],fg99=summary['p99_ms'])
  for p,a,b in [('pre','start','gpuBegin'),('gpu','gpuBegin','gpuFinish'),('post','gpuFinish','completed')]:
   s=[y[b]-y[a] for y in valid]
   item[p+'99']=pct(s,.99)
   item[p+'Max']=round(max(s),3)
  item['long']=sum(x['returned']-x['start']>=25 for x in r)
  item['late']=sum(x['completed']-x['start']>=25 for x in valid)
  for x in valid:
   if x['completed']-x['start']<25:continue
   parts=[x['gpuBegin']-x['start'],x['gpuFinish']-x['gpuBegin'],x['completed']-x['gpuFinish']]
   tails.append(dict(tag=tag,queue=int(x['queue']),idx=int(x['idx']),commit=round(x['returned']-x['start'],3),pre=round(parts[0],3),gpu=round(parts[1],3),post=round(parts[2],3),main=['pre','gpu','post'][parts.index(max(parts))]))
  records.append(item)
 table(d/'components.csv',records)
 if tails:table(d/'long.csv',tails)
 for arm in 'AC':
  a=[x for x in records if x['tag'][-1]==arm]
  print(arm,len(a),{k:sum(x[k] for x in a) for k in ('invalid','tmo','long','late')},{k:sum(x['main']==k and x['tag'][-1]==arm for x in tails) for k in ('pre','gpu','post')})
 print('longest',sorted(tails,key=lambda y:y['pre']+y['gpu']+y['post'],reverse=True)[:3])
if __name__=='__main__': {'screen':screen,'timeline':timeline}[sys.argv[1]]()
