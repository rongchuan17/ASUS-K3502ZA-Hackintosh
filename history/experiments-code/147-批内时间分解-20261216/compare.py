from phases import split
import statistics as st,sys,collections,json
from pathlib import Path
def inter(a,j,k):
 pts=sorted({x[idx] for x in a for idx in [j,k]})
 return sum(v-u for u,v in zip(pts,pts[1:]) if all(any(x[j]<=u<x[k] for x in lane) for lane in [a[:16],a[16:]]))/1e6
g=collections.defaultdict(list)
for n in sys.argv[1:]:
 d=json.load(open(n+'-after.json'))
 assert not d['issues'] and not d['observations'] and not d['rare']['faultCount']
 assert Path(n+'.err').read_text().count('installed hooks')==1
 a=[list(map(int,l.split())) for l in open(n+'.txt')]
 assert len(a)==416
 for i in range(1,13):
  b=a[32*i:32*i+32];x=b[0];mode=x[1]
  assert all(len(r)==18 and r[0]==i and r[2]==j and r[1]==mode for j,r in enumerate(b))
  assert all(y[7]<=z[6] for lane in [b[:16],b[16:]] for y,z in zip(lane,lane[1:]))
  phases=split(b)
  assert inter(b,8,9)==phases[4]
  ok=all(r[6]<=r[13]<=r[14]<=r[12] for r in b)
  v=[(x[12]-x[15])/1e6,(max(y[7] for y in b)-x[15])/1e6,x[16],inter(b,6,7),phases[4],inter(b,13,14) if ok else -1,*phases[5:8],(x[17]-x[15])/1e6,abs(b[16][6]-x[6])/1e6]
  print(n,i,mode,*[round(t,4) for t in v])
  g[mode].append(v)
for mode,z in sorted(g.items()):
 print('mode',mode,len(z),*[round(st.median(t),4) for t in zip(*z)],'positive',*[sum(x[j]>0 for x in z) for j in [3,4,5]],'invalid',sum(x[5]<0 for x in z))
