from bcs import *
for p in sys.argv[1:]:
 ev=events(p);r=list(jobs(ev[0]));v=[]
 for x,y,z,c in waits(ev[2]):
  if y-x<1000:continue
  at=[(s,t,k) for s,t,k in r if s<=x<t]
  if len(at)!=1:continue
  s,t,k=at[0]
  v.append((y-x,t-x,y-t,z-y))
  print('wait',round(x),k,round(y-x),round(t-x),round(y-t),[(k,round(b-a)) for a,b,k in r if t<=a<y])
 print('long',p,len(v),'medians',*[round(median(w),2) for w in zip(*v)],'coverage',sum(0<=b<=a and b>=.8*a for a,b,_,_ in v))
