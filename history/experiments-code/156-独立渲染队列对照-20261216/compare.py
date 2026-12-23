from depth import *
from math import ceil
def med(v):return round(st.median(v),3)
def p95(v):return round(sorted(v)[ceil(len(v)*.95)-1],3)
def get(n):
 frames=[list(map(float,l.split())) for l in open(n+'.panel')]
 rows=[list(map(int,l.split())) for l in open(n+'.txt')]
 assert len(rows)==212
 assert Path(n+'.err').read_text().count('installed hooks')==1
 t=[r[5]*1e6 for r in frames if r[5]>0]
 assert t==sorted(t)
 print(n,"duplicates",len(t)-len(set(t)))
 t=sorted(set(t))
 assert 8000<st.median(b-a for a,b in zip(t,t[1:]))<8700
 gaps=[(a+8333,b-a) for a,b in zip(t,t[1:])]
 batch=[]
 for i in range(1,13):
  r=[x for x in rows if x[0]==i]
  k=1<<r[0][1]
  assert [x[2] for x in r]==list(range(0,32,k))
  s=r[0][4]/1000;end=r[0][12]/1000
  assert t[0]<s-50000<s<end and s+50000<t[-1]
  batch.append([k,(end-s)/1000,r[0][16],*[sum(s+lo<=a<s+hi and dt>12500 for a,dt in gaps) for lo,hi in [(-33333,0),(0,33333),(0,50000)]]])
 z=events(n)
 data=[[1000*(r[b]-r[a]) for a,b in [(0,1),(1,7),(7,2),(2,5),(0,5)]] for r in frames[5:-5] if r[5]>0]
 print(n,'frames+gaps',len(t),sum(dt>12500 for a,dt in gaps),'med,p95',*[(med(v),p95(v)) for v in zip(*data)])
 print('batch med max waits pre post33 post50',med([x[1] for x in batch]),round(max(x[1] for x in batch),3),*[sum(x[i] for x in batch) for i in range(2,6)])
 return batch,z
groups=collections.defaultdict(list)
for n in sys.argv[1:]:
 batch,z=get(n)
 groups[n[0]].extend(z)
for k,z in groups.items():
 print('group',k);report(z)
