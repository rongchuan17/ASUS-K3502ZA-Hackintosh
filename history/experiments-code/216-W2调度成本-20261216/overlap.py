from reverse import *
import bisect
blits=list(jobs(ev[2]))
bt=[v[0] for v in blits];be=[v[1] for v in blits]
assert all(y<=s for (x,y,k),(s,t,h) in zip(blits,blits[1:]))
ticks=sorted(r[0] for r in ev[2])
def near(a,x):
 i=bisect.bisect_left(a,x)
 return min(a[max(i-1,0):i+1],key=lambda v:abs(v-x))-x
def overlapped(a,b):
 return sum(min(b,y)-max(a,x) for x,y,h in blits[bisect.bisect_right(be,a):bisect.bisect_left(bt,b)]) if b>a else 0
def group(prefix,f):
 r=[];delays=[]
 for seq,x,a,b,t,u,pre,span,cost,ctx,s,y in f:
  obs=ticks[bisect.bisect_left(ticks,x):bisect.bisect_right(ticks,a)]
  dist=abs(near(be,a))
  rest=max(y-x,0)
  r.append([pre,span,rest,overlapped(x,a),len(obs),dist,abs(near(ticks,a)),overlapped(x,b)])
  if pre>=1000:delays.append(r[-1])
 describe(prefix+' pre span remaining bcs-pre ticks end-dist tick-dist bcs-total',r)
 for label,v in [('all',r),('delayed',delays)]:
  if not v:continue
  print(label,len(v),'anytick >=2ticks >half end10 end50 tick10 tick50',*[sum(int(fn(z)) for z in v) for fn in (lambda v:v[4]>0,lambda v:v[4]>=2,lambda v:v[3]>0.5*v[0],lambda v:v[5]<=10,lambda v:v[5]<=50,lambda v:v[6]<=10,lambda v:v[6]<=50)])
print(sys.argv[1],'BCS entries jobs',len(ticks),len(blits))
free=[v for v in high if not any(v[1]<y and x<v[3] for x,y,z in cs)]
group('free',free)
group('long entry early',[v for v in high if v[-1]-v[-2]>=2000 and v[2]<v[-1]-100])
group('long entry near exit',[v for v in high if v[-1]-v[-2]>=2000 and abs(v[2]-v[-1])<=100])
