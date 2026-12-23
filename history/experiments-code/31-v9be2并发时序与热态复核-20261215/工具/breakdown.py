from context import *
from verify423 import data
d=out/sys.argv[1]
allrows=[];summary=[]
for item in data(d/'results.csv'):
 tag=item['tag']
 rows_in=rows(d/(tag+'.csv'))
 slow=[];bad=0;ordered=[]
 for x in rows_in:
  s,a,b,c,r=[x[k] for k in ['start','gpuBegin','gpuFinish','completed','returned']]
  if not (0<s<=a<=b<=c):
   bad+=1;continue
  parts=[min(r,a)-s,max(0,a-r),b-a,c-b]
  check(abs(sum(parts)-(c-s))<.00002 and min(parts)>=0,'sum')
  names=['commit','queue','gpu','callback']
  entry=dict(tag=tag,queue_id=int(x['queue']),idx=int(x['idx']),start=s,duration=round(c-s,4),returned_after_begin=int(r>a),main=names[parts.index(max(parts))])
  entry.update({k:round(v,5) for k,v in zip(names,parts)})
  ordered.append(entry)
  if c-s>=25:slow.append(entry)
 allrows+=slow
 row=dict(tag=tag,ordered=len(ordered),invalid=bad,late=len(slow),timeouts=int(float(item['timeouts'])),returned_after_begin=sum(x['returned_after_begin'] for x in ordered))
 for k in names:
  row[k]=sum(y['main']==k for y in slow)
  row[k+'Max']=round(max(y[k] for y in ordered),4)
 summary.append(row)
 print(*row.values())
table(d/'stages.csv',summary)
if allrows:table(d/'tails.csv',allrows)
for arm in 'AC':
 g=[r for r in summary if r['tag'][-1]==arm]
 print(arm,{k:sum(y[k] for y in g) for k in ['invalid','late','timeouts','returned_after_begin']+names})
