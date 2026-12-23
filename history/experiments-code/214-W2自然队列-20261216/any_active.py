from deadline import *
for window in [250000,1000000]:
 stats=collections.Counter();naive=collections.Counter();err=[];seen=set()
 for a in sorted(g['long']+[r for r in g['other'] if r[5]>0],key=lambda v:v[-1]):
  x=a[-1]
  candidates=[b for b in g['clear'] if 0<x-b[-1]<=window and b[-1]-b[0]+b[4]<=x and abs(a[0]-b[0])<=500 and b[-1] not in seen]
  if not candidates:continue
  b=min(candidates,key=lambda b:abs(a[0]-b[0]))
  seen.add(b[-1])
  idx=bisect.bisect_right(ct,x)-1
  s,y,h=cs[idx];assert y-x==a[5]
  # Prior samples of the same context, including short executions.
  history=[t-u for u,t,k in cs[max(0,idx-500):idx] if k==h and t<=x and t>=x-1000000]
  if len(history)<5:continue
  rem=max(0,median(history[-15:])-(x-s))
  slack=b[3]-(a[0]-b[0])
  late=a[4]-b[4]>4000
  stats[rem>slack,late]+=1;naive[a[5]>slack,late]+=1;err.append(abs(rem-a[5]))
 print('prior-only control, any active CCS',window,len(err),stats,'known residual',naive,'median error',median(err) if err else None)
