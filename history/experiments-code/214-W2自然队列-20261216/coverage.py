from classify import *
f=collections.defaultdict(list)
for a,b,h in jobs(ev[0]):
 if h!=7:continue
 hits=[v for v in d['q8'][bisect.bisect_left(ts,b-1):bisect.bisect_right(ts,b+15)] if not v[4]]
 if len(hits)!=1:f['callback'].append([b-a]);continue
 seq,t,u,c,_=hits[0];u=u if u!=None else ages.get(t)
 if not u or seq not in q:f['missing'].append([b-a]);continue
 x=t-u;z=q[seq]
 if abs(z[1]-x)>20:g='q6-offset'
 elif x>a+1:g='after'
 elif bisect.bisect_right(qt,x+20)-bisect.bisect_left(qt,x-20)!=1:g='close'
 else:g='strict'
 f[g].append([b-a,a-x,x-z[1],t-b,int(z[2:4]==[0,1])])
print(sys.argv[1],[(g,len(v),[round(median(a)) for a in zip(*v)]) for g,v in f.items()])
