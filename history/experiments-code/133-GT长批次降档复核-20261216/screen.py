from pathlib import Path
import json,collections,bisect
for base in ('131-*','132-*'):
 seen=set();counts=collections.Counter();hits=collections.Counter()
 for p in next(Path('..').glob(base)).glob('*.json'):
  d=json.loads(p.read_text())
  q=d['choices']['rows'];t=[r[1] for r in q]
  assert t==sorted(t) and all(y[0]==x[0]+1 for x,y in zip(q,q[1:]))
  ext={(a,b):u for a,b,u,c in d['rare']['matches']}
  for end,age,cost,eng,ok,new in d['phase']['events']:
   if not ok or new or cost>=4095:continue
   if age==16383:age=ext.get((end,eng),0)
   if age<6000 or end-age-200000<t[0] or end>t[-1] or (end,eng) in seen:continue
   seen.add((end,eng))
   counts[eng]+=1
   # Trailing RCS choices at callback only. Not a policy window.
   n=bisect.bisect_left(t,end)-bisect.bisect_left(t,end-200000)
   if n<60:hits[eng]+=1
 print(base,counts,hits)
