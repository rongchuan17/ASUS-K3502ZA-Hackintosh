from statistics import median
from collections import Counter
from pathlib import Path
import sys,json
def analyze(name):
 data=[list(map(int,l.split())) for l in open(name+'.txt')]
 assert len(data)==19 and data[0][0]==-1
 triplets=[{} for _ in range(6)]
 for j,row in enumerate(data):
  i,m,enc,launch,ret,render,end,w,cs,ce,rs,re=row
  assert i==j-1 and m in (0,1,2) and enc<=launch<=ret<=render<=end
  assert launch<=cs<=ce<=end and launch<=rs<=re<=render
  if i<0:continue
  triplets[i//3][m]=[(ret-launch)/1000,(re-launch)/1000,(render-launch)/1000,(end-launch)/1000,(render-enc)/1000,(end-enc)/1000,w,max(0,min(re,ce)-max(rs,cs))/1000]
 assert all(len(t)==3 for t in triplets) and len({tuple(r) for r in triplets})==6
 print('commit,render GPU end,render host,both host,render total,both total,waits,overlap envelope')
 for m in range(3):
  print(m,*[round(median(v),1) for v in zip(*(r[m] for r in triplets))])
 for m,k in [(1,0),(2,1),(2,0)]:
  print(m,'minus',k)
  for idx in (1,4,5):
   delta=[r[m][idx]-r[k][idx] for r in triplets]
   print(idx,round(median(delta),1),sum(v<0 for v in delta))
if __name__=='__main__':analyze(sys.argv[1])
