import q9,sys
from bcs import *
from bisect import bisect_left,bisect_right
def pairs(path):
 with open(path,'rb') as f:
  while True:
   a=f.read(262176)
   if not a:return
   yield a,f.read(262176)
tag=sys.argv[1]
m=records(tag+'/events.bin')
ev=events(tag+'/events.bin')
e=q9.merge(pairs(tag+'/q9.bin'))
edges=list(q9.edges(e))
batches=q9.batches(e)
raw=[v for v in e if v.engine==2 and v.kind==1]
by={w.seq:(s,p,w,target) for s,p,w,target in edges}
t4500=sorted(v[2]/1e3 for v in m.values() if v[1]==4500 and v[3]==2)
ct=collections.Counter()
g=[]
rcs=list(jobs(ev[0]))
resume=[(v[0],u[0]) for u,v in zip(ev[2],ev[2][1:]) if v[2]==0x888 and u[2]==1]
entry=dict(resume)
completed=[v[0] for v in ev[2] if v[2]==24]
span={}
for x,y,z,c in waits(ev[2]):
 a=entry[x]
 i=bisect_left(completed,a)
 if not i or completed[i-1]<e[0].begin/1000 or z>e[-1].end/1e3:continue
 left=completed[i-1]
 v=[w for w in raw if left<w.begin/1e3<x]
 ct[len(v)]+=1
 if len(v)!=1 or v[0].seq not in by:continue
 s,p,w,target=by[v[0].seq]
 if p.arg!=c or not w.end<=s.begin<=p.begin<a*1000:continue
 dispatch=[t for t in t4500 if left<t<a]
 if len(dispatch)!=1 or dispatch[0]*1e3<=p.begin:continue
 redo=[t for t in t4500 if x<t<y]
 if len(redo)!=1:continue
 t=redo[0]
 prior=[(r,u,k) for r,u,k in rcs if x<u<t]
 targets={(p.arg,s.engine) for s,p,ww,ss in batches if s.ch==w.arg}
 ctx=prior[-1][2] if prior else None
 gap=t-prior[-1][1] if prior else None
 g.append((x,y-x,w.value,w.arg,ctx,gap,tuple(sorted(targets)),target is not None))
 span[x]=left
print('windows #poll',ct)
for limit in [0,1000,4000]:
 group=[v for v in g if v[1]>=limit]
 print('min us',limit,len(group),'target ring,ctx at submit,last rcs,stamp',collections.Counter((v[3],v[6],v[4],v[7]) for v in group))
 print('pause',summary([v[1] for v in group]),'last exit to resubmit',summary([v[5] for v in group if v[5]!=None]))
print('unique',len(set(v[2:4] for v in g)),len(g))
