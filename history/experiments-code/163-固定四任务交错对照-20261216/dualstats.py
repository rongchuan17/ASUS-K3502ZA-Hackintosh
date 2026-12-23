import sys,statistics as st
from pathlib import Path
from collections import defaultdict
data=defaultdict(dict)
for name in sys.argv[1:]:
 r=[list(map(int,l.split())) for l in open(name+'.txt')]
 frames=[list(map(float,l.split())) for l in open(name+'.panel')]
 assert len(r)==168 and all(x[6]==4 for x in frames)
 times=sorted(set(x[5]*1e9 for x in frames if x[5]>0))
 assert 8e6<st.median(b-a for a,b in zip(times,times[1:]))<8.7e6
 for i in range(1,21):
  rows=[x for x in r if x[0]==i]
  t=rows[0];k=1<<t[1]
  assert [x[2] for x in rows]==list(range(0,32,k))
  parallel=(i%4 in (2,3))!=bool(int(name[-1]))
  overlap=sum(max(0,min(a[7],b[7])-max(a[6],b[6])) for a in rows if a[2]<16 for b in rows if b[2]>=16)
  assert parallel or overlap==0
  covered=times[0]<t[4]<t[4]+5e7<times[-1]
  gaps=sum(t[4]<=a+8333333<t[4]+5e7 and b-a>12500000 for a,b in zip(times,times[1:]))
  data[k][i,parallel]=[(t[12]-t[4])/1e6,(max(x[7] for x in rows)-t[15])/1e6,overlap/1e6,t[16],gaps if covered else None]
for k,d in sorted(data.items()):
 for p in (False,True):
  v=[r for (i,f),r in d.items() if f==p]
  print(k,p,len(v),*[round(st.median(x),4) for x in list(zip(*v))[:3]],sum(r[3] for r in v),sum(r[4] or 0 for r in v))
if len(sys.argv)==3:
 for k,d in sorted(data.items()):
  assert len(d)==40
  pairs=[(d[i,False],d[i,True]) for i,p in d if not p]
  full=[(a,b) for a,b in pairs if None not in (a[4],b[4])]
  print(k,'paired full',len(full),'gaps',sum(a[4] for a,b in full),sum(b[4] for a,b in full),'parallel total wins',sum(b[0]<a[0] for a,b in pairs),'commit wins',sum(b[1]<a[1] for a,b in pairs))
