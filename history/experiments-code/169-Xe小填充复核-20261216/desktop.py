from pathlib import Path
import sys,statistics as st,collections
sys.path.insert(0,str(next(Path('..').glob('167-*'))))
from intervals import extract
for n in ('ca0','cb1'):
 f=str(next(Path('..').glob('167-*'))/n)
 q=[]
 for l in open(f+'.ws'):
  if l.startswith('R '):
   a,b,i,t,g=map(int,l.split()[1:])
   if i==0:q.append((a/1000,b/1000,t/1000,g/1000))
 groups=collections.defaultdict(list)
 for row in extract(f):
  gap,updated,rem,delta,sep,still,t,end=row
  before=[r for r in q if r[1]<end and r[2]<end]
  after=[r for r in q if r[0]>end and r[2]==end]
  if not before or not after or end-before[-1][1]>1600 or after[0][0]-end>1600:continue
  g=before[-1][3];progress=[r for r in after if r[3]>g]
  if not progress or progress[0][1]-end>12000:continue
  a=progress[0];diff=a[3]-g
  groups[gap>=5000].append((diff,a[1]-end,after[0][3]==g,still,gap))
 for k,v in sorted(groups.items()):
  for strict in [False,True]:
   z=[r for r in v if not strict or (r[2] and r[3])]
   if z:print(n,k,strict,len(z),*[round(st.median(c),2) for c in list(zip(*z))[:2]],'gt5ms',sum(r[0]>5000 for r in z))
