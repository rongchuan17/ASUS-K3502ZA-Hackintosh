import json,sys,statistics as st,collections
from pathlib import Path
data=collections.defaultdict(list)
for n in sys.argv[1:]:
 d=json.load(open(n+'-after.json'))
 assert not d['issues'] and not d['rare']['faultCount']
 assert Path(n+'.err').read_text().count('installed hooks')==1
 rows=[list(map(int,l.split())) for l in open(n+'.txt')]
 assert len(rows)==416
 frames=[list(map(float,l.split())) for l in open(n+'.panel')]
 assert all(x[6]==4 for x in frames)
 v=sorted(set(round(x[5]*1e6) for x in frames if x[5]>0))
 done={round(x[5]*1e6):round(x[10]*1e6) for x in frames if x[5]>0}
 q=d['choices']['rows'];w=d['trace']['intervals_us']
 print(n,len(v),v[0],v[-1],q[0][1],q[-1][1],w[0][1],d['gt1'])
 for i in range(1,13):
  a=[x for x in rows if x[0]==i]
  m=a[0][1];k=sorted(a,key=lambda x:x[6])
  assert [r[2] for r in k]==[list(range(32)),list(range(16,32))+list(range(16)),[j//2+16*(j%2) for j in range(32)]][m]
  t=k[0][6];lo=t/1000;hi=lo+33333
  times=[(x-t)/1e6 for x in [k[-1][7],min(r[8] for r in a[16:]),max(r[11] for r in a[16:]),max(r[11] for r in a[:16]),k[0][12]]]
  spans=[(x,y) for x,y in zip(v,v[1:]) if lo<=x<hi]
  gaps=[(x,y) for x,y in spans if y-x>12500]
  cover=v[0]<lo<hi<v[-1]
  waits=[sum(1 for b,e,h,s in w if not s and h==eng and b<hi and e>lo) for eng in ('rcs','ccs','bcs')] if w[0][1]<lo else [-1]*3
  print(n,i,m,round(lo),*[round(x,3) for x in times],cover,len(spans),len(gaps),*waits)
  data[m].append(times+[int(cover),len(spans),len(gaps),sum(done[y]<=x for x,y in gaps),*waits])
for m,z in sorted(data.items()):
 print('mode',m,len(z),*[round(st.median(x),3) for x in list(zip(*z))[:5]],'max',round(max(x[4] for x in z),3))
 z=[x for x in z if x[5]]
 print('display',len(z),*[sum(x) for x in list(zip(*z))[6:9]],'wait',sum(x[9]>=0 for x in z),*[sum(max(0,y) for y in x) for x in list(zip(*z))[9:]])
