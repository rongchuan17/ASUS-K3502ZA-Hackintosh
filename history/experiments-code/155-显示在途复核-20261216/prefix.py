from depth import *
def score(n,kind):
 d=json.load(open(n+'-after.json'))
 seq=sorted((t,k) for _,t,k,c in d['q7']['display']['rows'] if k in (2,kind))
 ticks=[t for t,k in seq];s=lo=0;depth=[];last=[]
 for t,k in seq:
  s+=1 if k==2 else -1
  lo=min(lo,s)
  depth.append(s-lo)
  if k==kind:last.append(t)
 counts=collections.Counter()
 for lng,dep,_,_,_,_,_,t in events_cached[n]:
  near=last[bisect_left(last,t-100):bisect_right(last,t+100)]
  if len(near)!=1:counts['unmatched']+=1;continue
  j=bisect_left(ticks,near[0])
  counts['disagree']+=int(depth[j]!=dep)
  counts['baseline',lng,depth[j]]+=1
  for lead in [250,1000,2000,4000]:
   i=bisect_right(ticks,t-lead)-1
   counts[lead,lng,depth[i]]+=1
 return counts
for paths in [sorted(glob.glob('../154-*/[abd].panel')),sys.argv[1:]]:
 events_cached={p[:-6]:events(p[:-6]) for p in paths}
 for k in [6,3,4]:
  c=sum((score(n,k) for n in events_cached),collections.Counter())
  print(k,'missing',c['unmatched'],'disagree',c['disagree'])
  for lead in ['baseline',250,1000,2000,4000]:
   print(lead,[[c[lead,y,i] for i in range(3)] for y in (False,True)])
   if k!=6:break
