from pathlib import Path
import sys,json,collections,statistics
p=next(Path('..').glob('171-*'))
sys.path.insert(0,str(p.resolve()))
from align import parse
d=json.loads((p/'end.json').read_text());assert not d['issues']
frames=[r for r in parse(p/'main.spin') if r[0]==1]
events=sorted((t,k) for _,t,k,_ in d['q7']['display']['rows'])
depth={};level=0
for t,k in events:
 level+=(k==2)-(k==6)
 if k==6:depth[t]=level
classes=collections.defaultdict(collections.Counter)
totals=collections.defaultdict(list)
for x,y in zip(depth,list(depth)[1:]):
 if x*1000<frames[0][3] or y*1000>frames[-1][4] or not 7500<y-x<18000:continue
 s=next((t for t,k in events if x<t<y and k==2),None)
 if not s or s-x>=8333:continue
 q=[t-cost for _,t,tier,bit,why,flags,cost in d['q6']['rows'] if (tier,bit)==(0,1) and cost!=None and -800<=t-s<=300]
 if len(q)!=1 or q[0]<=x:continue
 end=q[0]
 group=(depth[x]-min(depth.values()),int(y-x>12500))
 totals[group].append(end-x)
 for _,a,b,start,finish,f,last,k in frames:
  if not x*1000<=start<=finish<end*1000:continue
  def label():
   for key in ['IOAccelCommandQueueSubmitCommandBuffers','IOAccelResourceCreate','allocAndBindPrimary','commitAndWait','waitUntilCompleted','mach_msg','semaphore_wait','__ulock_wait','Metal','SkyLight']:
    if any(key in frame for frame in f):return key
   return f[-1].split(' +')[0][:38] if f else 'other'
  classes[group][label()]+=b-a+1
for g,v in totals.items():print(g,len(v),statistics.median(v),classes[g].most_common(8))
