from phases import split
import statistics as st,json,sys,collections
from pathlib import Path
g=collections.defaultdict(list)
for n in sys.argv[1:]:
 d=json.load(open(n+'-after.json'));assert not d['issues'] and not d['rare']['faultCount'] and not d['observations']
 assert Path(n+'.err').read_text().count('installed hooks')==1
 rows=[list(map(int,l.split())) for l in open(n+'.txt')]
 assert len(rows)==212
 frames=[list(map(float,l.split())) for l in open(n+'.panel')]
 assert all(x[6]==4 for x in frames)
 v=sorted(set(x[5]*1e6 for x in frames if x[5]>0))
 for i in range(1,13):
  a=[x for x in rows if x[0]==i]
  x=a[0];k=1<<x[1];assert [y[2] for y in a]==list(range(0,32,k))
  t=x[4]/1e3;end=x[12]
  assert v[0]<t<t+33333<v[-1]
  missed=[(l,r) for l,r in zip(v,v[1:]) if t<=l+8333<t+33333 and r-l>12500]
  val=[(x[15]-x[4])/1e6,(end-x[15])/1e6,(end-x[4])/1e6,x[16],len(missed)]
  print(n,i,k,*[round(t,3) for t in val])
  g[k].append(val)
for k,z in sorted(g.items()):
 print('pack',k,len(z),*[round(st.median(v),3) for v in zip(*z)],'max',round(max(x[2] for x in z),3),'waits',sum(x[3] for x in z),'gaps',sum(x[4] for x in z))
