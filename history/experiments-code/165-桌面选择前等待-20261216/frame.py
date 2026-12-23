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
  pick=[t for _,t,tier,bit,*_ in q if tier==0 and bit==1 and x<=t<y]
  hits=[(u,v) for u,v in spans if any(u-150<=t<=u+1 for t in pick) and v<y]
  end=round(b[4]*1e6)
  if end<=0:continue
  yield (r-l>12500,s-x>=8333),[s-x,end-x,round(b[10]*1e6)-x,pick[0]-x if pick else None,max([v-x for u,v in hits] or [0]),len(pick),r-l]
G=collections.defaultdict(list)
for p in sys.argv[1:]:
 for k,v in run(p):G[k].append(v)
for k,L in sorted(G.items()):
 print(k,len(L),'medians',*[st.median([x for x in col if x!=None] or [0]) for col in zip(*L)],'GPU done by prior',sum(v[1]<=0 for v in L),'callback by prior',sum(v[2]<=0 for v in L),'tier picks',sum(v[5]>0 for v in L),'end>8ms',sum(v[4]>8333 for v in L))
