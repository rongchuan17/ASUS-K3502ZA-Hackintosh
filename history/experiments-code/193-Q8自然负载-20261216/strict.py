from occupancy import *
from collections import Counter
for label,paths in [('desktop',[Path(n+'.json') for n in 'abc']),('panel',next(Path('..').glob('188-*')).glob('*-after.json'))]:
 data=[r for p in paths for r in rows(p,label=='desktop',True)]
 for begin,end in [(0,3500),(3500,4500),(4500,8334)]:
  chunk=[r for r in data if begin<=r[1]<end]
  print(label,begin,len(chunk),sum(r[0] for r in chunk),'late within 100us of push',sum(r[0] and r[2]<=100 for r in chunk))
 for late in (False,True):
  v=[r for r in data if r[0]==late]
  print(label,late,'selection <=100us',sum(r[2]<=100 for r in v),'max',max(r[2] for r in v),'over budget eliminating push->selection',sum(r[6]-r[2]>=8333 for r in v),'first over',sum(r[6]>=8333 for r in v))
d=[json.load(open(n+'.json')) for n in ['start','a','b','c']]
for k in ['perf-rb-submits-rcs','perf-rb-submits-ccs','perf-rb-submits-bcs','rcs-q-nonempty-calls','rcs-q-empty-probes','rcs-q-past-tail','rcs-q-no-progress','rcs-q-multi-record']:
 print(k,d[-1]['counters'][k]-d[0]['counters'][k])
print('gt1',[(s['gt1']['decisions'],s['gt1']['heavy'],s['gt1']['changed']) for s in d])
