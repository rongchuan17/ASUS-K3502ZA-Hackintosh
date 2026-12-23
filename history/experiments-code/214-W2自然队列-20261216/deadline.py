from arrival import *
from statistics import median
ev0,ev1=ev[1][0][0],ev[1][-1][0];ev=display_events
raw=d['q7']['display']['rows']
assert all(b[0]==a[0]+1 for a,b in zip(raw,raw[1:]))
g=collections.defaultdict(list)
for i,(tm,k) in enumerate(ev):
 if k!=6 or i+6>=len(ev):continue
 block=ev[i:i+7]
 if [z for _,z in block]!=[6,3,4,2,5,6,3]:continue
 sub,f,t=block[3][0],block[4][0],block[5][0]
 if not ev[0][0]<=tm<sub<f<t:continue
 near=[v for v in high if tm<v[1]<f and -800<=v[1]-sub<=300]
 if len(near)!=1:continue
 seq,x,a,b,cb,age,pre,span,cost,z,s,y=near[0]
 if not (ev[0][0]<x and x>=ev0 and b<=ev1):continue
 kind='long' if y-s>=2000 else ('clear' if not any(x<cy and b>cx for cx,cy,_ in cs) else 'other')
 g[kind].append((x-tm,age,f-cb,t-f,t-tm,max(0,y-x),cb-tm,f-tm,pre,span,x))
for kind,r in g.items():
 describe(kind+' phase age false-cb true-false gap remaining end false pre active',r)
 print('within500',sum(abs(v[2])<=500 for v in r),'false before cb',sum(v[2]<0 for v in r))
 print('gap bins',collections.Counter(round(v[4]/8333) for v in r).most_common(6))
for tol,limit in [(250,1e9),(250,1000000),(500,250000),(500,100000)]:
 score=collections.Counter();model=collections.Counter();pairs=[];aa=g['long'];bb=g['clear'];used=set()
 for dt,dist,i,l in sorted((abs(a[0]-b[0]),abs(a[-1]-b[-1]),i,l) for i,a in enumerate(aa) for l,b in enumerate(bb) if abs(a[0]-b[0])<=tol and abs(a[-1]-b[-1])<=limit):
  if ('a',i) in used or ('b',l) in used:continue
  used.update([('a',i),('b',l)]);a,b=aa[i],bb[l]
  # Estimate the slack from an unexposed control. No exposed completion times enter this predictor.
  slack=b[3]-(a[0]-b[0])
  score[(a[5]>slack,a[4]-b[4]>4000)]+=1
  if a[4]-b[4]>4000:
   for margin in [0,500,1000,1500,2000,3000,4000,5000]:
    if a[5]-slack<=margin:model[margin]+=1
  pairs.append([a[k]-b[k] for k in (0,1,2,3,4,7,8,9)])
 describe(str((tol,limit))+' matched phase age false-cb true-false gap false pre active',pairs)
 print('gap +4ms/-4ms',sum(v[4]>4000 for v in pairs),sum(v[4]<-4000 for v in pairs))
 print("predicted,observed",score,"ideal reduction",model)

for limit in (250000,1000000):
 seen=set();base=g['clear'];diff=[]
 for _,_,i,l in sorted((abs(a[0]-b[0]),abs(a[-1]-b[-1]),i,l) for i,a in enumerate(base) for l,b in enumerate(base) if i<l and abs(a[0]-b[0])<=500 and abs(a[-1]-b[-1])<=limit):
  if i in seen or l in seen:continue
  seen.update((i,l));diff.append(base[l][4]-base[i][4])
 print('clear controls',limit,len(diff),sum(x>4000 for x in diff),sum(x< -4000 for x in diff))
