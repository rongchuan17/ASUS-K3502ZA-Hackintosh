from pathlib import Path
import json,sys,collections,statistics as st
exec(Path('fixed.py').read_text().split('exec(s)')[0])
exec(s.replace("yield (r-l","yield x,(r-l"))
g=collections.defaultdict(list)
for n in sys.argv[1:]:
 d=json.load(open(n+'-after.json'))
 q=d['q6']['rows']
 assert not d['q6']['excluded']
 for x,k,v in run(n):
  if v[2] is not None:continue
  pick=x+8333
  prev=[r[4] for r in q if x<=r[1]<pick]
  g[k].append([8333,len(prev),int('empty' in prev),int('no_credit_unprobed' in prev),sum(t not in ('empty','no_credit_unprobed') for t in prev)])
for k,L in sorted(g.items()):
 print(k,len(L),st.median(x[0] for x in L),*[sum(col) for col in list(zip(*L))[1:]])
