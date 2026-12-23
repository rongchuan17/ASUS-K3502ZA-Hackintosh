from pathlib import Path
import json,sys,collections,statistics as st
def load(n):
 rows=[list(map(int,l.split())) for l in open(n+'.txt')]
 frames=[list(map(float,l.split())) for l in open(n+'.panel')]
 assert all(r[6]==4 for r in frames)
 times=sorted(set(r[5]*1e9 for r in frames if r[5]>0))
 gap=[(a+8333333,b-a) for a,b in zip(times,times[1:])]
 assert 8e6<st.median(dt for a,dt in gap)<8.7e6
 starts=[int(l.split()[2]) for l in open(n+'.err') if l.startswith('start ')]
 assert len(starts)==len(rows)==20
 for suffix in ('before','after'):
  d=json.load(open(n+'-'+suffix+'.json'))
  assert not d['issues'] and not d['rare']['faultCount']
 out={}
 for i,(row,t) in enumerate(zip(rows,starts)):
  assert row[0]==i
  if i and times[0]<t-20000000 and t+50000000<times[-1]:
   out[i]=[row[3]/1e6,row[4]/1e6,*[sum(t+lo<=a<t+hi and dt>12500000 for a,dt in gap) for lo,hi in ((-20000000,0),(0,25000000),(0,50000000))]]
 print(n,len(times),sum(dt>12500000 for a,dt in gap),len(out))
 return out
groups=collections.defaultdict(list)
for key in sys.argv[1:]:
 a=load('b'+key);b=load('x'+key)
 for i in sorted(a.keys()&b.keys()):
  groups['multi' if i%5 in (0,2,4) else 'few' if i%5==1 else 'fallback'].append((a[i],b[i]))
for k,L in groups.items():
 print(k,len(L),'wins',sum(y[1]<x[1] for x,y in L))
 for label,v in zip(['base','new'],zip(*L)):
  print(label,*[round(st.median(c),3) if i<2 else sum(c) for i,c in enumerate(zip(*v))])
