import json,sys
from collections import Counter
def analyze(path,seen):
 d=json.load(open(path));assert not d['issues'] and not d['rare']['faultCount']
 session=d['session']
 ev=d['q7']['display']['rows'];q=d['q8']
 assert all(b[0]==a[0]+1 for r in [ev,q] for a,b in zip(r,r[1:]))
 times=sorted(t for _,t,k,_ in ev if k==6)
 long={(t,e):u for t,e,u,_ in d['rare']['matches']}
 jobs=[]
 for t,u,c,e,done,changed in d['phase']['events']:
  if not done or changed or u<2000:continue
  if u==16383:
   if (t,e) not in long:continue
   u=long[t,e]
  jobs.append((t-u,t,e,c))
 for a,b,e,c in jobs:
  if e!='ccs' or b-a<6000 or a<max(times[0],q[0][1]) or b>min(times[-1],q[-1][1]):continue
  if (session,b) in seen:continue
  seen.add((session,b))
  r=[(x,y,h) for x,y,k,h in jobs if k=='rcs' and max(a,x)<min(b,y)]
  gaps=[(x,y) for x,y in zip(times,times[1:]) if x<b and y>a]
  if not gaps:continue
  x,y=max(gaps,key=lambda z:z[1]-z[0])
  sub=[t-x for _,t,k,_ in ev if k==2 and x<t<y]
  print(path,b,'ccs',b-a,c,'rcs start/end relative to CCS start/end,cb',[(i-a,j-b,h) for i,j,h in r][:4],'max gap',y-x,'submit offsets',sub[:4],'RCS completions within',sum(a<t<b for _,t,*_ in q))
if __name__=='__main__':
 seen=set()
 for p in sys.argv[1:]:analyze(p,seen)
 print('unique',len(seen))
