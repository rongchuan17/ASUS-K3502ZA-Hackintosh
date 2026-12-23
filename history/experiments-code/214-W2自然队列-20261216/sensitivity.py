from classify import *
prev=sorted([v[0] for k in (0,1,2) for v in ev[k]])
prev0=sorted(v[0] for v in ev[0])
groups=collections.defaultdict(list)
def age(v,s):
 i=bisect.bisect_right(v,s)
 return s-v[i-1] if i else -1
for a,b,h in jobs(ev[0]):
 if h!=7:continue
 hits=[v for v in d['q8'][bisect.bisect_left(ts,b-1):bisect.bisect_right(ts,b+15)] if not v[4]]
 if len(hits)!=1:continue
 seq,t,u,c,_=hits[0];u=u if u!=None else ages.get(t)
 if not u or seq not in q:continue
 x=t-u;z=q[seq];sel=z[1]
 if not (z[2:4]==[0,1] and sel-1<=x<=a+1 and (seq+1 not in q or q[seq+1][1]>x)):continue
 pos=bisect.bisect_right(ct,x)-1
 s,y,ctx=cs[pos] if pos>=0 else (0,0,None)
 if s<=x<y and y-s>=2000:label='long'
 elif any(x<cy and b>cx for cx,cy,_ in cs):continue
 else:label='free'
 groups[label].append([t-sel,u,x-sel,a-x,b-a,age(prev,sel),age(prev0,sel)])
print(sys.argv[1])
for label,r in groups.items():
 print(label,len(r),'age from selection,age from submit,delta,pre,active,prior any,prior RCS')
 for lo,hi in [(0,21),(21,10000000),(0,10000000)]:
  g=[v for v in r if lo<=v[2]<hi]
  if g:print(lo,hi,len(g),[round(median(a)) for a in zip(*g)],'delta >=1ms',sum(x[2]>=1000 for x in g))
