from statistics import median
from pathlib import Path
import sys
groups={}
for name in sys.argv[1:]:
 rows=[list(map(int,r.split())) for r in open(name+'.txt')]
 assert len(rows)==560
 for i in range(4,16):
  batch=[r for r in rows if r[0]==i]
  n=batch[0][1];k=(n+1)//2
  assert [r[2] for r in batch]==list(range(n))
  ready,commit,end=batch[0][4],batch[0][6],batch[0][12]
  overlap=max(0,min(batch[k-1][5],batch[-1][5])-max(batch[0][5],batch[k][5]))
  groups[name,i]=((commit-ready)/1e6,(end-ready)/1e6,overlap/1e6)
for n in range(4):
 ids=range(4+n,16,4)
 for key in sys.argv[1:]:
  print([11,32,33,64][n],key,*[round(median(z),3) for z in zip(*(groups[key,i] for i in ids))])
 for key in (0,1):
  diffs=[groups[b,i][key]-groups[p,i][key] for b,p in zip(sys.argv[1::2],sys.argv[2::2]) for i in ids]
  print('encoding' if not key else 'overall',sum(d>0 for d in diffs),len(diffs),round(median(diffs),3))
