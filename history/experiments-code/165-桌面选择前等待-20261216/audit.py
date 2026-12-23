import sys,json,statistics as st,collections
from pathlib import Path
from bisect import bisect_left
def run(n):
 d=json.load(open(n+'-after.json'))
 assert not d['issues'] and not d['rare']['faultCount']
 frames=[list(map(float,l.split())) for l in open(n+'.panel')]
 assert all(r[6]==4 for r in frames)
 disp=d['q7']['display'];assert not disp['excluded']
 rows=sorted((t,k) for _,t,k,c in disp['rows'] if k in (2,6))
 done=[];sub=[];level=0;dep={}
 for t,k in rows:
  level+=1 if k==2 else -1
  if k==6:done.append(t);dep[t]=level
  else:sub.append(t)
 q=d['q6']['rows']
 ext={(t,e):a for t,e,a,c in d['rare']['matches']}
 spans=[(t-ext.get((t,e),a),t) for t,a,c,e,ok,chg in d['phase']['events'] if e=='rcs' and ok and not chg and (a<16383 or (t,e) in ext)]
 for a,b in zip(frames,frames[1:]):
  l,r=[round(x[5]*1e6) for x in (a,b)]
  if not done[0]+40000<l<r<done[-1]-1000:continue
  i=bisect_left(done,l-100);j=bisect_left(done,r-100)
  if j!=i+1 or abs(done[i]-l)>100 or abs(done[j]-r)>100 or done[j+1]<=r+100:continue
  x=done[i];y=done[j]
  if dep[x]!=min(dep.values()):continue
  pending=[t for t in sub if x<=t<y]
  if not pending:continue
  s=pending[0]
  if not spans[0][1]+20000<x<y<spans[-1][1]-1000 or not q[0][1]<x<y<q[-1][1]:continue

  if x+8333>=q[-1][1] or x+8333>=spans[-1][1]:continue
  tier=[t for _,t,lev,bit,*_ in q if x-30000<=t<x+8333 and (lev,bit)==(0,1)]
  picks=[t-x for t in tier if t>=x]
  hits=[]
  for u,v in spans:
   if not x<=u<x+8333:continue
   candidates=[r for r in q if u-150<=r[1]<=u+1]
   if len(candidates)!=1 or candidates[0][2:4]!=[0,1]:continue
   if any(u+1<r[1]<v-5 for r in q):continue
   hits.append((u-x,v-x))
  yield x,(r-l>12500,s-x>=8333),[s-x,len(picks),picks[0] if picks else None,hits]
def datasets():
 for group,names in [(162,['cd0','cd1']),(163,['c0','c1']),(164,['ct0','ct1'])]:
  for name in names:yield str(next(Path('..').glob(str(group)+'-*'))/name)
def union(rows,l,r):
 total=0
 for a,b in sorted(rows):
  if b<=l or a>=r:continue
  total+=min(b,r)-max(l,a);l=max(l,b)
 return total
G=collections.defaultdict(list)
for n in datasets():
 d=json.load(open(n+'-after.json'));q=d['q6']['rows'];p=d['q7']['push']
 assert not p['excluded'] and not d['q6']['excluded']
 assert all(b[0]==a[0]+1 for a,b in zip(q,q[1:]))
 seq=sorted((t,t+c) for _,t,k,c in p['rows'] if c!=None)
 for x,k,v in run(n):
  if v[2]==None:continue
  y=x+v[2]
  candidates=[r for r in q if r[1]==y]
  if len(candidates)!=1 or candidates[0][-1]==None:continue
  duration=candidates[0][-1]
  old=[t-c-1 for _,t,_,_,reason,state,c in q if x<=t<y and reason=='empty' and c!=None]
  if not old:continue
  low=max(old)
  if low<=seq[0][0] or y>=seq[-1][0]:continue
  pushes=[(a,b) for a,b in seq if b>=low and a<=y+1]
  if len(pushes)!=1:continue
  ext={(t,e):age for t,e,age,c in d["rare"]["matches"]}
  end=x+v[0]
  if end>q[-1][1]-50:continue
  sels=[r for r in q if y<=r[1]<end]
  dominant=[r[1] for r in sels if r[2:4]==[0,1]]
  if not dominant:continue
  intervals=list(zip(dominant,dominant[1:]+[end]))
  l,r=max(intervals,key=lambda z:z[1]-z[0])
  sp=[(t-ext.get((t,e),age),t) for t,age,c,e,ok,chg in d['phase']['events'] if e=='rcs' and ok and not chg and (age<16383 or (t,e) in ext)]
  overlap=union(sp,l,r)
  other=[z for z in sels if l<z[1]<r]

  p0=[(u,w) for u,w in seq if l<u<=r+1]
  ev=[(t-l,age,ok,chg) for t,age,c,e,ok,chg in d['phase']['events'] if e=='rcs' and l<t<=r+150]
  wait=[(a0,b0) for a0,b0,e,sat in d['trace']['intervals_us'] if e=='rcs']

  assert all(c is not None for _,_,_,c in p['rows'])
  assert d['trace']['intervals_us'][0][1]<l and d['trace']['snapshot_ns']>r*1000
  latency=r-p0[-1][0] if p0 else None
  G[k].append((r-l,latency,union(wait,l,r),overlap,len(other),len(p0)))
for k,L in sorted(G.items()):
 print(k,len(L),'near',sum(t!=None and 0<=t<=100 for gap,t,*_ in L),'wait',sum(w>0 for gap,t,w,*_ in L))
 for lag in (True,False):
  v=[a for a in L if (a[2]>0)==lag]
  if v:print('wait',lag,len(v),'medians',[st.median([x for x in c if x!=None] or [0]) for c in zip(*v)],'single',sum(a[5]==1 for a in v))
