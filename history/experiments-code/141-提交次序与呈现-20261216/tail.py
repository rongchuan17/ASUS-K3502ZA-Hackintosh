from pathlib import Path
from statistics import median
for key in ['b3','p3','b4','p4']:
 rows=[list(map(int,l.split())) for l in next(Path('..').glob('140-*/'+key+'.txt')).read_text().splitlines()]
 for i in [7,11,15]:
  a=[r for r in rows if r[0]==i]
  t=a[0][6]
  out=[]
  for batch in [a[:32],a[32:]]:
   out.extend([min(x[8] for x in batch),max(x[9] for x in batch),max(x[10] for x in batch),max(x[11] for x in batch)])
  print(key,i,*[round((x-t)/1e6,3) for x in [a[-1][7],*out,a[0][12]]])
