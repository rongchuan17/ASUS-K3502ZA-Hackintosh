from bcs import *
def report(p):
 v=records(p)
 q=sorted((a[2]/1000,a[1],a[6]) for a in v.values() if a[3]==2 and 4500<=a[1]<=4505)
 prev=None;rows=[]
 for j,(x,k,h) in enumerate(q):
  if k==4505:prev=x
  if k!=4500 or prev==None:continue
  z=q[j:j+5]
  if [l[1] for l in z]!=[4500,4501,4502,4504,4505]:continue
  rows.append((x-prev,z[1][0]-x,z[1][2],z[2][2]))
 print(p,'N',len(rows),'poll,delay',sum(bool(r[2]) for r in rows),sum(bool(r[3]) for r in rows))
 for lo,hi in zip([0,1000,4000,5000,6000,10000],[1000,4000,5000,6000,10000,1e10]):
  g=[a for gap,a,h,d in rows if lo<=gap<hi]
  print(lo,summary(g),'over50',sum(t>50 for t in g),'total',round(sum(g)))
for p in sys.argv[1:]:report(p)
