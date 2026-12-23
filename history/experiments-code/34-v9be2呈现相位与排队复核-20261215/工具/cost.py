"""Associate native restart records per session, channel, request kind and executing thread."""
from replay import a, root, table, check
import re,statistics as st
from collections import Counter
def ms(s):
 h,m,sec=s.split(':')
 return (int(h)*60+int(m))*60000+int(sec.replace('.',''))
rows=[]
for name,idx,start,end,source,skip in [
 ('080221',28,'08:01:20','08:06:38',a/'first-waits.log',next(root.glob('32-v9be2共享域*/证据/recovery.log'))),
 ('083718',27,'08:36:45','08:41:39',a/'watchdog.log',a/'second.log')]:
 def pick(f,op):
  items=[]
  for x in f.read_text().splitlines():
   if not (x.startswith('2026-12-15 ') and start<=x[11:23]<end and '(IOAcceleratorFamily2)' in x):continue
   match=re.search(r'kernel\[0:(\w+)\].*?GPURestart'+op+r' stampIdx='+str(idx)+r' type=(\d+)\b',x)
   if not match:continue
   wait=re.search(r'waitingOnIdx=(\d+)',x)
   items.append((x[11:23],*match.groups(),wait[1] if wait else ''))
  return sorted(items)
 deq=pick(source,'Dequeued');skips=pick(skip,'Skipped')
 check(len(deq)==40+(idx==27) and len(skips)==40,'length')
 cur=[]
 for i,(t,thread,kind,wait) in enumerate(deq):
  limit=deq[i+1][0] if i+1<len(deq) else end
  z=[x for x in skips if t<=x[0]<limit and x[1:3]==(thread,kind)]
  check(len(z)==(i<40) and kind=='2','unique matching event')
  cur.append(dict(tag=name,index=idx,thread='0x'+thread,waiting_on=wait,kind=kind,dequeue=t,skipped=z[0][0] if z else '',elapsed_ms=ms(z[0][0])-ms(t) if z else ''))
 rows.extend(cur)
 print(name,'waiting_on',Counter(x['waiting_on'] or 'not_logged' for x in cur))
 for group in ['all','early','terminate']:
  r=[x for x in cur if x['skipped'] and (group=='all' or (x['thread']=='0x6f')==(group=='terminate'))]
  times=[x['elapsed_ms'] for x in r];span=ms(r[-1]['skipped'])-ms(r[0]['dequeue'])
  print(name,group,len(times),'min/median/max',min(times),st.median(times),max(times),'sum/span_ms',sum(times),span,'fraction',round(sum(times)/span,4))
table('recovery-cost.csv',rows)
