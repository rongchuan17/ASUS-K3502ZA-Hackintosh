from arrival import *
by=collections.defaultdict(list)
for v in high:
 if v[-1]-v[-2]<2000:continue
 seq,x,a,b,t,u,pre,span,cost,ctx,s,y=v
 by[ctx].append([y-s,y-x,a-x,b-a,b-y,u,cost])
for k,v in sorted(by.items(),key=lambda z:-len(z[1]))[:7]:
 describe('ctx '+str(k)+' ageC,rem,pre,active,exit offset,ageR,callback',v)
print('close,late over 2ms',sum(abs(r[4])<=100 for g in by.values() for r in g),sum(r[4]>2000 for g in by.values() for r in g))
for k,n in collections.Counter(k for k,v in rows).most_common(5):
 gr=[v for key,v in rows if key==k]
 cross=[v for v in gr if v[-1]-v[-2]>=2000]
 free=[v for v in gr if not any(x<v[3] and y>v[1] for x,y,z in cs)]
 print(k,n,'free',summary(free),'overlap',summary(cross),'before',sum(v[3]<v[-1]-100 for v in cross))
