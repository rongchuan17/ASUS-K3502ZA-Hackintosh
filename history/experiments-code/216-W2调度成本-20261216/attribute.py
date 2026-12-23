# Score completed, unmerged queue increments for held-out windows.
from classify import *
from owners import load
owners,samples=load(tag)
def increments():
 for k,z in samples.items():
  for i in range(1,len(z)):
   x,y,t,g,last=z[i]
   if t<=z[i-1][2] or not last-100<=t<=y+100:continue
   h=i
   while h+1<len(z) and z[h+1][2]==t:h+=1
   delta=z[h][3]-z[i-1][3]
   if delta>0:yield t,delta,k,z[h][1]
def match():
 cand=sorted(increments());ts=[v[0] for v in cand]
 for s,t,h in cs:
  if t-s<2000:continue
  choices=[]
  for sub,gpu,k,poll in cand[bisect.bisect_left(ts,s-1000):bisect.bisect_right(ts,s+50)]:
   if poll<t-500 or abs(gpu-(t-s))>500:continue
   choices.append((k,round(s-sub),round(gpu-(t-s))))
  yield (s,t,h),choices
if __name__=='__main__':
 totals=collections.Counter();matched=collections.Counter();pairs=collections.Counter()
 for (s,t,h),opts in match():
  totals[h]+=1
  if len(opts)!=1:continue
  k,dt,dg=opts[0];matched[h]+=1;pairs[h,k]+=1
  if len(cs)<20:print(h,k,dt,dg)
 for h,k in pairs:print('context',h,'queue',k,owners[k],pairs[h,k],matched[h],totals[h])
 print('matched',sum(matched.values()),sum(totals.values()))
