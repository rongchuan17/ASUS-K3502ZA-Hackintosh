from pathlib import Path
import ast
from collections import defaultdict
r=defaultdict(lambda:[0,0,0,0])
for line in Path('phase.log').read_text().splitlines():
 group,lo,hi,n=map(int,line.split()[:4])
 x=ast.literal_eval(line[line.index('['):line.index(']')+1])
 assert sum(x)==n
 if lo==1:continue
 for k in (group,0):
  j=0 if lo==0 else 2
  r[k][j]+=sum(x[:2]+x[-2:])
  r[k][j+1]+=n
for k,(a,b,c,d) in sorted(r.items()):print(k,a,b,round(a/b*100,2),c,d,round(c/d*100,2))
