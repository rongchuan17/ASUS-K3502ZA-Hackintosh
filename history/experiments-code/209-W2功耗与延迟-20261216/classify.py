from joint import *
from activity import events,jobs
import bisect
tag=sys.argv[1]
ev=events(tag+'/events.bin')
q={r[0]:r for r in d['q6']['rows']}
ts=[v[1] for v in d['q8']]
qt=[v[1] for v in d['q6']['rows']]
assert ts==sorted(ts) and qt==sorted(qt)
j=extract(d)
ages={t:t-s for s,t,k in j['rcs']}
cs=list(jobs(ev[1]));ct=[v[0] for v in cs]
assert all(y<=i for (x,y,k),(i,jj,h) in zip(cs,cs[1:]))
def classify():
 for a,b,ctx in jobs(ev[0]):
  if not ev[0][0][0]<=a<b<=ev[0][-1][0]:continue
  hits=[v for v in d['q8'][bisect.bisect_left(ts,b-1):bisect.bisect_right(ts,b+15)] if not v[4]]
  if len(hits)!=1:continue
  seq,t,u,c,_=hits[0];u=u if u!=None else ages.get(t)
  if not u or seq not in q:continue
  x=t-u
  if abs(q[seq][1]-x)>20 or x>a+1 or bisect.bisect_right(qt,x+20)-bisect.bisect_left(qt,x-20)!=1:continue
  _,_,tier,bit,*_=q[seq]
  i=bisect.bisect_right(ct,x)-1
  s,y,z=cs[i] if i>=0 else (0,0,-1)
  flag=i>=0 and s<=x<y
  yield (ctx,tier,bit),[seq,x,a,b,t,u,a-x,b-a,t-b,z if flag else -1,s if flag else 0,y if flag else 0]
rows=list(classify())
def summary(r):
 if not r:return []
 return [len(r)]+[round(median(a)) for a in list(zip(*r))[5:9]]
if __name__=='__main__':
 print('matched',len(rows))
 for k,n in collections.Counter(k for k,v in rows).most_common():
  g=[v for key,v in rows if key==k]
  free=[v for v in g if not v[-1] and not any(v[1]<y and s<v[3] for s,y,z in cs)]
  long=[v for v in g if v[-1]-v[-2]>=2000]
  print(k,n,'free n,age,pre,active,tail',summary(free),'overlap',summary(long))
  if not long:continue
  for kind,f in [('early',lambda u:u< -100),('close',lambda u:abs(u)<=100),('short',lambda u:100<u<=2000),('late',lambda u:u>2000)]:
   r=[v for v in long if f(v[3]-v[-1])]
   if r:print(kind,summary(r),'remaining,entry-offset,exit-offset',*[round(median(v[i]-v[-1] for v in r)) for i in (1,2,3)],'entry near',sum(abs(v[2]-v[-1])<=100 for v in r),'ctx',collections.Counter(v[9] for v in r).most_common(4))
