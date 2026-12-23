from display import *
data=[v for v in display(json.load(open(next(Path('..').glob('172-*/b-before.json'))))) if not v[6] and v[2]<4500]
for window in [250000,500000,1000000]:
 for tol in [250,500,1000]:
  possible=sorted((abs(x[2]-y[2]),abs(x[0]-y[0]),x,y) for x in data for y in data if x[4]>0==y[4] and abs(x[2]-y[2])<=tol and abs(x[0]-y[0])<=window)
  taken=set();pairs=[]
  for _,__,x,y in possible:
   if x[0] in taken or y[0] in taken:continue
   taken.update([x[0],y[0]])
   pairs.append((x[2]-y[2],x[3]-y[3],x[4],x[3]-x[4]-y[3],x[1]-y[1],x[1]>12500,y[1]>12500))
  if pairs:print(window,tol,len(pairs),*[median(t) for t in list(zip(*pairs))[:5]],sum(t[5] for t in pairs),sum(t[6] for t in pairs))
