from pathlib import Path
from statistics import median
import json,collections,sys
def extract(d):
 assert not d['issues'] and not d['rare']['faultCount']
 long={(t,e):v for t,e,v,_ in d['rare']['matches']}
 jobs=collections.defaultdict(list)
 for t,u,cb,e,done,ch in d['phase']['events']:
  if not done or ch or u<2000:continue
  if u==16383:u=long[t,e]
  jobs[e].append((t-u,t,cb))
 return jobs
def examine(d):
 jobs=extract(d);rcs=jobs['rcs'];ccs=jobs['ccs']
 print('jobs',[(e,len(r),sum(x[1]>y[0] for x,y in zip(r,r[1:]))) for e,r in jobs.items()])
 if not ccs:return []
 a=min(s for s,e,_ in ccs);b=max(e for s,e,_ in ccs)
 out=[]
 q=d['q6']['rows']
 for x,y,cb in rcs:
  if not a<=x<y<=b:continue
  sel=[v for v in q if abs(v[1]-x)<=70]
  tier=sel[0][2] if len(sel)==1 else -1
  near=min(ccs,key=lambda v:abs(v[1]-y))
  at=[v for v in ccs if v[0]<=x<v[1]]
  if len(at)>1:continue
  out.append((x,y,tier,y-x,near[1]-y,at[0][1]-x if at else 0,cb))
 for k in [-1,0,2]:
  for flag in [True,False]:
   r=[v for v in out if v[2]==k and bool(v[5])==flag]
   if r:print('tier',k,'during',flag,'n',len(r),'med',median(v[3] for v in r),'6ms',sum(v[3]>=6000 for v in r),'end +-100',sum(abs(v[4])<=100 for v in r),'cb p50',median(v[6] for v in r))
 for e in ['ccs','bcs']:
  offsets=[min(rcs,key=lambda j:abs(j[1]-t))[1]-t for s,t,c in jobs[e]]
  print(e,'RCS before/after 100us',sum(-100<=v<0 for v in offsets),sum(0<=v<=100 for v in offsets))
 return out
if __name__=='__main__':
 for name in sys.argv[1:]:
  print(name);examine(json.load(open(name)))
