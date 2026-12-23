import json,struct,collections,statistics as st
from pathlib import Path
bins=collections.defaultdict(list)
for group in [104,106]:
 root=next(Path('..').glob(str(group)+'-*'))
 for p in sorted(root.glob('?C-dual.bin')):
  n=p.name[:2]
  d=list(struct.iter_unpack('<13Q',p.read_bytes()[20:]))
  a,b=[json.loads((root/(n+'-'+k+'.json')).read_text()) for k in ('before','after')]
  tr=b['trace'];ev=[(x*1000,y*1000,k) for x,y,k,z in tr['intervals_us'] if not z and y*1000>a['trace']['snapshot_ns']]
  assert len(ev)==tr['count']-a['trace']['count']
  lo=min(x[0] for x in d);hi=max(x[8] for x in d)
  spans=sorted((x[i],x[i+1]) for x in d for i in (4,6))
  end=0
  for s,e in spans:
   if end and s-end>1e6 and lo+17e6<s<hi-17e6:
    cat='1-3' if s-end<=3e6 else '3-5' if s-end<=5e6 else '>5'
    for k in ['rcs','ccs','bcs']:
     times=[y for x,y,j in ev if j==k]
     bins[cat,k].append([min([abs(y-s-shift*1000) for y in times]+[10**12])<=100000 for shift in [-16666,-8333,-4000,0,4000,8333,16666]])
   end=max(end,e)
for k,v in sorted(bins.items()):print(k,len(v),*[sum(x) for x in zip(*v)])
