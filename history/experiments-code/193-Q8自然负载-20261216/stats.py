from collections import Counter,defaultdict
from statistics import median
import json,sys
def analyze(n):
 d=json.load(open(n+'.json'));r=list(map(json.loads,open(n+'.jsonl')))
 assert not d['issues'] and not d['rare']['faultCount'] and len(r)==17
 a,b=r[0]['t'],r[-1]['t']
 q=d['choices']['rows'];events=d['phase']['events']
 display=sorted((t,k) for _,t,k,c in d['q7']['display']['rows'])
 assert all(l<=a<b<=h for l,h in [(q[0][1],q[-1][1]),(events[0][0],d['phase']['snapshot_ns']//1000),(display[0][0],display[-1][0])])
 assert all(y[0]==x[0]+1 for x,y in zip(q,q[1:]))
 q=[x for x in q if a<=x[1]<b]; detail=[x for x in d['q6']['rows'] if a<=x[1]<b]
 assert [x[0] for x in q]==[x[0] for x in detail]
 print(n,len(q),'peak',max(x['h'] for x in r),'powerW',*[round(((r[-1][k]-r[0][k])%2**32)*1e6/((b-a)*2**r[0]['u']),2) for k in ('pkg','ia','gt')])
 print('peers, vacant, depth>1, remains',sum(x[3]!=x[5] for x in q),sum(x[7] for x in q),sum(x[4]>1 for x in q),sum(x[6] for x in q))
 print(Counter(x[4] for x in detail if x[2:4]!=[0,1]))
 print('engines >=2ms',Counter(e for t,u,_,e,done,ch in events if a<=t<b and done and not ch and u>=2000))
 depth={};level=0
 for t,k in display:
  level+=(k==2)-(k==6)
  if k==6:depth[t]=level
 low=min(depth.values())
 out=[]
 for x,y in zip(depth,list(depth)[1:]):
  if not a<=x<y<b or depth[x]!=low or not 7500<=y-x<=18000:continue
  s=next((t for t,k in display if x<t<y and k==2),None)
  if not s or s-x>=8333:continue
  jobs=[(t-u,t) for t,u,_,e,done,ch in events if e=='rcs' and done and not ch and 2000<=u<16383 and -800<=t-u-s<=300]
  if len(jobs)!=1:continue
  st,end=jobs[0]
  picks=[z for z in detail if abs(z[1]-st)<=70]
  if len(picks)!=1 or picks[0][2:4]!=[0,1] or picks[0][-1] is None:continue
  pushes=[v for _,v,*_ in d['q7']['push']['rows'] if x<v<=picks[0][1]]
  if not pushes:continue
  temp=min(r,key=lambda v:abs(v['t']-x))
  out.append([y-x>12500,st-x,end-st,end-x,picks[0][-1],picks[0][1]-max(pushes),temp['h'],end-x>=8333])
 return out
out=sum([analyze(n) for n in sys.argv[1:]],[])
for flag in (False,True):
 v=[x for x in out if x[0]==flag]
 if v:print('late',flag,len(v),'medians',*[median(c) for c in list(zip(*v))[1:-1]],'first late',sum(x[-1] for x in v))
