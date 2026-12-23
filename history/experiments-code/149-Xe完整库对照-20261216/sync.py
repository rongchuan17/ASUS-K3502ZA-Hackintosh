from natural_stats import *
for d in ds[1:]:
 p=d['phase']['events']
 q=d['trace']['intervals_us']
 for e,f in [('rcs','ccs'),('ccs','rcs')]:
  for low,high in [(3000,8333),(8333,1000000)]:
   ts=[b for a,b,eng,sat in q if not sat and eng==e and low<=b-a<high and a>max(q[0][1],p[0][0])+50000 and b<p[-1][0]-10000]
   ends=[t for t,age,c,eng,done,_ in p if eng==f and done]
   print(d['time'][11:19],e,low,len(ts),*[sum(any(abs(t-b-delay)<=100 for t in ends) for b in ts) for delay in (-4000,-1000,0,1000,4000)])
