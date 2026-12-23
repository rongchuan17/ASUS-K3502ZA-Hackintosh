from pathlib import Path
import statistics as st,collections
for root in [Path('初版'),Path('.')]:
 d=collections.defaultdict(list)
 for l in (root/'证据/bench.log').read_text().splitlines():
  key,n,t=l.split()
  d[key,n].append(float(t))
 for n in ['1','2','4','8']:
  a,b=[st.median(d[t+'.inc',n]) for t in ('base','zero')]
  print(root,n,round(a,3),round(b,3),round(b/a,2))
