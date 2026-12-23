from statistics import median
from pathlib import Path
import json,sys
def rows(path,window=True,strict=False):
 d=json.loads(path.read_text())
 assert not d['issues'] and not d['rare']['faultCount']
 q=d['q8'];p=d['phase']['events']
 assert all(x[0]+1==y[0] for x,y in zip(q,q[1:]))
 ages={t:u for t,u,c,e,ok,ch in p if ok and e=='rcs' and not ch and u<16383}
 events=sorted((t,k) for _,t,k,_ in d['q7']['display']['rows'])
 depth={};level=0
 for t,k in events:
  level+=(k==2)-(k==6)
  if k==6:depth[t]=level
 sel=d['q6']['rows'];push=d['q7']['push']['rows']
 a=max(q[0][1],p[0][0],sel[0][1],push[0][1])
 b=min(q[-1][1],sel[-1][1],push[-1][1])
 if window:
  rr=list(map(json.loads,open(path.with_suffix('.jsonl'))))
  a=max(a,rr[0]['t']);b=min(b,rr[-1]['t'])
 else:
  times=[float(l.split()[5])*1e6 for l in path.with_name(path.stem[:-6]+'.panel').read_text().splitlines()[23:120]]
  a=max(a,times[0]-100);b=min(b,times[-1]+100)
 for x,y in zip(depth,list(depth)[1:]):
  if not a<=x<y<b or depth[x]!=min(depth.values()) or not 7500<=y-x<=18000:continue
  s=next((t for t,k in events if x<t<y and k==2),None)
  if not s or s-x>=8333:continue
  jobs=[(t-u,t) for t,u in ages.items() if 2000<=u and -800<=t-u-s<=300]
  if len(jobs)!=1:continue
  st,end=jobs[0]
  choices=[z for z in sel if abs(z[1]-st)<=70]
  if len(choices)!=1 or choices[0][2:4]!=[0,1] or choices[0][-1] is None:continue
  choose=choices[0][1]
  pushes=[v for _,v,*_ in push if x<v<=choose]
  if not pushes:continue
  last=max(pushes)
  if strict:
   i=choices[0][0]
   idx=i-d['choices']['rows'][0][0]
   if idx<=0 or d['choices']['rows'][idx][4]!=1:continue
   prev=d['choices']['rows'][idx-1][1]
   since=[v for _,v,*_ in push if prev<v<=choose]
   if since!=[last]:continue
  intervals=[];bad=False
  for _,t,u,cb,ch in q:
   if not x<t<=end:continue
   age=ages.get(t,u)
   if age is None or ch:bad=True;break
   if t==end:continue
   l=max(t-age,x);r=min(last,t)
   if l<r:intervals.append((l,r))
  if bad or not any(t==end for _,t,*_ in q):continue
  occupied=0;cursor=x
  for l,r in sorted(intervals):
   occupied+=max(0,r-max(cursor,l));cursor=max(cursor,r)
  yield (y-x>12500,last-x,choose-last,occupied,last-x-occupied,end-st,end-x,len(pushes))
if __name__=='__main__':
 for label,paths in [('desktop',[Path(n+'.json') for n in 'abc']),('panel',next(Path('..').glob('188-*')).glob('*-after.json'))]:
  data=[r for p in paths for r in rows(p,label=='desktop')]
  for late in [False,True]:
   v=[r for r in data if r[0]==late]
   if v:print(label,late,len(v),'medians',*[median(c) for c in list(zip(*v))[1:]],'majority',sum(2*r[3]>=r[1] for r in v),'over500us',sum(r[2]>500 for r in v))
