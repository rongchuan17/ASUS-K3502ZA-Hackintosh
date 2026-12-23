"""GPU time is device-reported. Look for simultaneous silence across multiple queues."""
from context import *
from verify423 import data
prev=next(root.parent.glob('30-v9be2等待通知*'))
d=prev/'证据/timeline' if sys.argv[1]=='prior' else out/(sys.argv[1]+'-timeline')
results=[]
for info in data(d/'results.csv'):
 tag=info['tag'];r=rows(d/(tag+'.csv'))
 check(len(r)==2880 and all(x['start']<=x['returned'] and x['start']<=x['completed'] for x in r),'timestamps')
 events=sorted((x[k],k,x['idx']) for x in r for k in ['start','returned','gpuBegin','gpuFinish','completed'] if x[k]>0)
 end=max(x['completed'] for x in r);start=min(x['start'] for x in r)
 stalled=[x for x in r if x['completed']-x['start']>=25]
 merged=[]
 for x in sorted(stalled,key=lambda q:q['start']):
  if merged and x['start']<=merged[-1][1]:merged[-1][1]=max(merged[-1][1],x['completed'])
  else:merged.append([x['start'],x['completed']])
 longest=[]
 for subset in [['gpuBegin','gpuFinish'],['start','returned','completed'],['completed'],['start','returned','completed','gpuBegin','gpuFinish']]:
  s=[y[0] for y in events if y[1] in subset]
  dur,a,b=max((b-a,a,b) for a,b in zip(s,s[1:]))
  longest.append(round(dur,3))
 count=lambda k,l:sum(x[k]<=a and x[l]>=b for x in r)
 waiting=[x for x in r if x['returned']<=a and x['gpuBegin']>=b]
 queued=set(x['queue'] for x in waiting)
 z=dict(tag=tag,total_ms=round(end-start,3),late=len(stalled),overlap_groups=len(merged),sum_ms=round(sum(x['completed']-x['start'] for x in stalled),3),union_ms=round(sum(v-u for u,v in merged),3),gpuGap=longest[0],cpuGap=longest[1],callbackGap=longest[2],jointGap=longest[3],offset_ms=round(a-start,3),in_commit=count('start','returned'),waiting_gpu=len(waiting),queues=len(queued),in_callback_wait=count('gpuFinish','completed'))
 print(*z.values());results.append(z)
table(out/(sys.argv[1]+'-gaps.csv'),results)
