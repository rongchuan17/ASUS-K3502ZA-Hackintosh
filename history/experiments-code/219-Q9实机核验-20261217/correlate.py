from classify import *
from collections import Counter,defaultdict
from bisect import bisect_left,bisect_right
import q9
def pairs(path):
 with open(path,'rb') as f:
  while True:
   a=f.read(262176)
   if not a:return
   yield a,f.read(262176)
data=tag+'/q9.bin'
steps=[(q9.header(a)[0],q9.header(b)[0]) for a,b in pairs(data)]
print('reads,peak step',len(steps),max(y[1]-x[0] for x,y in zip(steps,steps[1:])))
e=q9.merge(pairs(data))
batches=q9.batches(e)
print('seq',e[0].seq,e[-1].seq,Counter((r.engine,r.kind) for r in e))
print('batch',Counter((s.engine,s.ch,p.arg,len(w),len(st)) for s,p,w,st in batches).most_common(25))
print('wait',Counter((s.engine,s.ch,p.arg,w.arg,target.engine if target else None) for s,p,w,target in q9.edges(e)).most_common(25))
push=[p for p in e if p.kind==4 and p.engine==0]
p7=d['q7']['push']['rows']
l=max(p7[0][1],min(p.begin//1000 for p in push))+100
h=min(p7[-1][1],max(p.begin//1000 for p in push))-100
assert l<h
a7=Counter((x,u) for i,x,k,u in p7 if l<=x<=h)
a9=Counter((p.begin//1000,(p.end-p.begin)//1000) for p in push if l<=p.begin//1000<=h)
print('q7 vs q9',sum(a7.values()),sum(a9.values()),len(a7-a9),len(a9-a7))
assert a7==a9
def quant(r):
 if not r:return []
 r=sorted(r)
 return [len(r),round(median(r),1),round(r[int(.95*len(r))],1),round(max(r),1)]
Q=d['q6']['rows']
by=defaultdict(list)
for s,p,w,st in batches:
 if not s.engine:by[s.ch].append((p.begin/1000,p.end/1000,p.arg,w))
for v in by.values():v.sort()
previous={};matched={};classes=Counter()
for i,x,tier,bit,reason,state,cost in Q:
 prev=previous.get(bit);previous[bit]=x
 if not prev or not l<prev<x<h:continue
 z=by[bit];block=z[bisect_left(z,(prev-1,)):bisect_left(z,(x+1,))]
 classes[tier,bit,len(block)]+=1
 if len(block)!=1 or block[0][0]<=prev+1:continue
 matched[i]=block[0]
print('per bit push counts',classes.most_common(15))
groups=defaultdict(list)
for key,z in rows:
 i,x=z[:2]
 if i in matched:
  y,end,ctx,w=matched[i]
  groups[key,ctx].append((x-y,z[5],len(w),z[9]))
for k,r in sorted(groups.items(),key=lambda kv:-len(kv[1]))[:12]:
 print(k,'enqueue,age [n p50 p95 max]',quant([v[0] for v in r]),quant([v[1] for v in r]),'poll,ccs',Counter(x[2:] for x in r).most_common(6))
windows=Counter()
for i,z in enumerate(Q):
 if not i or not l<z[1]<h or z[4]!='no_credit_unprobed':continue
 nxt=next((r for r in Q[i+1:] if r[4]!='no_credit_unprobed'),None)
 if not nxt or nxt[1]>=h:continue
 windows[nxt[4]]+=1
 if nxt[2:4]==[0,1] and nxt[0] in matched:
  t,end,ctx,w=matched[nxt[0]]
  windows['already enqueued' if end+1<z[1] else 'later or ambiguous']+=1
  if end+1<z[1]:print('priority',z,nxt,t,end,ctx)
print('no credit',windows)
