"""Concurrent progress in a fixed 16.67 ms interval while a late presentation remains outstanding."""
from context import *
from bisect import bisect_left
oldgroup=sys.argv[1:]==['prior']
d=(next(root.parent.glob('29-v9be2驱动并发复核-*'))/'证据' if oldgroup else out)/'reference'
allrows=[]
for p in sorted(d.glob('[3-8][AC].csv')):
 z=load(p.with_suffix('.json'))
 check(z['start']['boot']==boot and sha(p)==z['metrics']['csv_sha256'] and sha(p.with_suffix('.worker.csv'))==z['metrics']['worker_csv_sha256'],'source')
 a=rows(p)
 b=rows(p.with_suffix('.worker.csv'))
 check(all(t['status']==4 for t in b),'worker')
 ends=sorted(t['done_mach_s'] for t in b)
 begins=[t['submit_mach_s'] for t in b]
 check(begins==sorted(begins),'submission order')
 for x in a:
  if x['host_to_present_ms']<=45 or not (x['host_t']<=x['commit_t']<=x['gpu_start_t']<=x['gpu_end_t']<=x['presented_t']):continue
  t=max(x['gpu_end_t'],x['final_present_at_t'])
  if x['presented_t']-t<1/60:continue
  check(abs((x['shown_wall_s']-x['presented_t'])-(b[0]['done_wall_s']-b[0]['done_mach_s']))<.001,'clocks')
  if not begins[0]<=t<t+1/60<=ends[-1]:continue
  idx=bisect_left(begins,t)
  j=bisect_left(ends,t+1/60)
  complete=sum(t<=w['submit_mach_s']<=w['done_mach_s']<t+1/60 for w in b[idx:bisect_left(begins,t+1/60)])
  allrows.append(dict(tag=p.stem,seq=x['tick_seq'],delay=round((x['presented_t']-t)*1000,3),callbacks=j-bisect_left(ends,t),new_complete=complete))
check(len(set(x['tag'] for x in allrows))==6,'coverage')
table(out/'reference'/('prior-overlap.csv' if oldgroup else 'overlap.csv'),allrows)
for arm in 'AC':
 r=[x for x in allrows if x['tag'][1]==arm]
 print(arm,len(r),'progress',sum(x['callbacks']>0 for x in r),'fresh',sum(x['new_complete']>0 for x in r),'median',stats.median(x['new_complete'] for x in r))
