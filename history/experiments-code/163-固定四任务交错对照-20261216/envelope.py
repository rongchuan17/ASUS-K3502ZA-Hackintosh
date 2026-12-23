import sys,statistics as st,collections
from pathlib import Path
exec(Path('fixed.py').read_text().split('exec(s)')[0])
exec(s.replace('yield (r-l','yield x,(r-l'))
g=collections.defaultdict(list)
for n in sys.argv[1:]:
 batches=[list(map(int,l.split())) for l in open(n+'.txt')]
 starts=[r[4]/1000 for r in batches if r[2]==0]
 spans=[(r[13]/1e3,r[14]/1e3) for r in batches if r[0]>0]
 for x,k,v in run(n):
  if not starts[1]<=x<=starts[-1]+50000:continue
  hit=any(a<x+8333 and b>x for a,b in [(r[4]/1e3,r[12]/1e3) for r in batches if r[0]>0])
  g[n,hit].append((k,v))
for k,L in sorted(g.items()):
 hits=[v[3][0] for _,v in L if v[3]]
 print(k,len(L),'long',sum(a for (a,b),v in L),'lateSubmit',sum(b for (a,b),v in L),'hits',len(hits),'late',sum(b>=8333 for a,b in hits),'medianDur',st.median([b-a for a,b in hits] or [0]))
