from pathlib import Path
from statistics import median
import re
for variant in ['base','new']:
 for v in ['opt','san']:
  lines=(Path('证据')/variant/(v+'.log')).read_text().splitlines()
  assert len(lines)==13
  vals=[]
  for i,l in enumerate(lines):
   fields=l.split();kv=dict((s.split('=')[0],int(s.split('=')[1])) for s in fields[1:9])
   assert kv['completed']==0
   if i==0:assert (kv['timeout'],kv['backoff'])==((9,0) if variant=='base' else (8,1))
   if i==1:assert (kv['timeout'],kv['backoff'])==(2,0)
   if i==2:assert (kv['timeout'],kv['backoff'])==((5,0) if variant=='base' else (2,3))
   if i>=3:
    assert (kv['timeout'],kv['backoff'])==((2,0) if variant=='base' else (1,1))
    vals.append(int(fields[-1]))
  print(variant,v,'n, min, median, max us',len(vals),min(vals),median(vals),max(vals))
for path in sorted(next(Path('..').glob('146-*')).glob('[bx][01].err')):
 vals=[list(map(int,l.split()[3:])) for l in path.read_text().splitlines() if l.startswith('wait ')]
 assert len(vals)==416
 print(path.name,len(vals),'pace waits, timeouts, split waits, drains',*[sum(x) for x in zip(*vals)])
