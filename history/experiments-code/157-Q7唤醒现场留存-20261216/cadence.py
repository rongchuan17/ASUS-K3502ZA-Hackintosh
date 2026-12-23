from reader import *
from incident import records
from statistics import median
a=[];old=set();durations=[];deltas=[];seen={};cpu=time.process_time()
for j in range(30):
 t=time.monotonic_ns();b=fetch(1);durations.append((time.monotonic_ns()-t)/1000)
 rows={r[0]:r for r in records(b)}
 if old:a.append(len(old&set(rows)))
 old=set(rows)
 for i,r in rows.items():assert seen.setdefault(i,r)==r
 if j:deltas.append((epoch(b)-prev)&0xffffffff)
 prev=epoch(b);time.sleep(.03)
print('cpu',time.process_time()-cpu,'read us',min(durations),median(durations),max(durations),'min overlap',min(a),'max delta',max(deltas),'unique',len(seen))
