from pathlib import Path
import struct,statistics as st,csv,collections
src=next(Path('..').glob('56-*/证据/phases'))
out=[]
def read(p,n=0):return list(struct.iter_unpack('<6Q',p.read_bytes()[n:]))
for p in sorted(src.glob('?*frames.bin')):
 r=read(p.with_name(p.name.replace('frames','eight')))
 assert len(r)==1440
 queues=[r[k:k+180] for k in range(0,len(r),180)]
 for q in queues:
  assert all(a<=b<=c<=d and a<=e<=f for a,b,c,d,e,f in q)
  assert all(max(x[3],x[5])<=y[0] for x,y in zip(q,q[1:]))
 start=max(q[0][0] for q in queues)
 end=min(q[-1][3] for q in queues)
 frames=read(p,421*8)
 assert len(frames)==210
 for index,(a,b,c,d,e,f) in enumerate(frames):
  if not start<=a<=d<=end:continue
  assert a<=b<=c<=d and b<=e<=f<=d
  z=sorted([c,e]+[x[4] for x in r if c<x[4]<e])
  gap,u,v=max((y-x,x,y) for x,y in zip(z,z[1:]))
  # Only requests whose render commit has already returned and whose timestamp is after this entire gap.
  outstanding=sum(x[1]<=u and x[4]>=v for x in r)
  # Compute commit intervals may include software waiting on prior render.
  blocked=sum(x[2]<=u and x[3]>=v for x in r)
  later=[i for i,q in enumerate(queues) for x in q if c<x[0]<=x[4]<e]
  out.append(dict(run=p.name[:2],idx=index,ms=(d-a)/1e6,encode=(b-a)/1e6,commit=(c-b)/1e6,wait=(e-c)/1e6,render=(f-e)/1e6,post=(d-f)/1e6,
     others=len(z)-2,later=len(later),distinct=len(set(later)),max_per_queue=max(collections.Counter(later).values(),default=0),
     gap=gap/1e6,outstanding=outstanding,compute_commit=blocked))
assert len(out)==833
with open('证据/windows.csv','w') as fp:
 w=csv.DictWriter(fp,fieldnames=list(out[0]));w.writeheader();w.writerows(out)
for label in ['1A','2A','A','0B','3B','B']:
 t=[x for x in out if x['run'].endswith(label)]
 long=[x for x in t if x['ms']>50]
 slow=[x for x in t if x['wait']>50]
 quiet=[x for x in slow if x['gap']>=50]
 print(label,len(t),'work>50',len(long),'wait>50',len(slow),'encode>50',sum(x['encode']>50 for x in long))
 for name,g in [('slow',slow),('gap>=50',quiet),('gap<50',[x for x in slow if x['gap']<50])]:
  if not g:continue
  print(name,len(g),'later>=1',sum(x['later']>0 for x in g),'two+ same queue',sum(x['max_per_queue']>=2 for x in g),'median later',st.median(x['later'] for x in g),'outstanding >=4',sum(x['outstanding']>=4 for x in g),'compute commit>=4',sum(x['compute_commit']>=4 for x in g))
 print('max wait',max(slow,key=lambda x:x['wait']))
print('negative wait',sum(x['wait']<0 for x in out))
