"""Time gaps in observed command callbacks. No GPU execution inference from a callback."""
from context import *
d=out/'drawing'
result=[]
with (d/'long-commits.csv').open() as fp:longs=list(csv.DictReader(fp))
for r in longs:
 tag=r['tag']
 a=rows(d/(tag+'.csv'))
 x=next(y for y in a if int(y['idx'])==int(r['idx']))
 start,end=x['start'],x['returned']
 spans=[y for y in a if y['returned']-y['start']>=25 and max(start,y['start'])<min(end,y['returned'])]
 arrivals=sorted(y['completed'] for y in a if start<=y['completed']<=end)
 ts=[start]+arrivals+[end]
 gap,t,u=max((u-t,t,u) for t,u in zip(ts,ts[1:]))
 pending=[y for y in a if y['returned']<=t and y['completed']>=u]
 result.append(dict(**r,overlap=len(spans),overlap_ms=round(max(0,min(y['returned'] for y in spans)-max(y['start'] for y in spans)),3),callbacks=len(arrivals),largest_gap_ms=round(gap,3),pending=len(pending),queues=len(set(y['queue'] for y in pending)),start_ms=round(start-min(y['start'] for y in a),3)))
table(d/'gaps.csv',result)
