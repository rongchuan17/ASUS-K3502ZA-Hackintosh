import sys,collections,statistics as st
from phases import split
groups=collections.defaultdict(list)
for n in sys.argv[1:]:
 rows=[list(map(int,l.split())) for l in open(n+'.txt')]
 for i in range(1,13):
  a=rows[32*i:32*i+32]
  intervals=[]
  for x in a:
   if x[14]<=x[13]:continue
   for y in a[16:]:
    if x[2]>=16 or y[14]<=y[13]:continue
    if min(x[14],y[14])>max(x[13],y[13]):
     intervals.append((x,y))
  p=split(a);start=min(x[6] for x in a)
  pts=sorted(set(y for x in a for y in x[13:15]))
  joint=0;total=0
  for t,u in zip(pts,pts[1:]):
   engines={x[2]//16 for x in a if x[13]<=t<x[14]}
   if engines:total+=u-t
   if len(engines)==2:joint+=u-t
  assert bool(intervals)==bool(joint)
  assert all(x[6]<=x[13]<=x[14]<=x[12] for x in a)
  groups[n[0],a[0][1]].append((p[0],p[2]+p[3]+p[4],total/1e6,joint/1e6,len(intervals),int(joint>0),max(x[9]-x[8] for x in a)/1e6))
for k,g in sorted(groups.items()):
 print(k,len(g),*[round(st.median(v),4) for v in zip(*g)],sum(x[5] for x in g),round(100*sum(x[3] for x in g)/sum(x[2] for x in g),2))
