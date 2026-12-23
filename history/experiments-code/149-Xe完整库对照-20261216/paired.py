from natural_stats import *
for e,f in [('rcs','ccs'),('ccs','rcs')]:
 for low,high in [(3000,8333),(8333,1000000)]:
  dt=[];ages=[];count=0;cost=[];post=[]
  for d in ds[1:]:
   p=d['phase']['events']; q=d['trace']['intervals_us']
   for a,b,eng,sat in q:
    if not (eng==e and not sat and low<=b-a<high and a>max(q[0][1],p[0][0])+50000 and b<p[-1][0]-10000):continue
    count+=1
    own=[r for r in p if r[3]==e and r[4] and -10<=b-r[0]-r[2]<=250]
    assert len(own)==1
    t,age,c=own[0][:3]
    cost.append(c);post.append(b-t-c)
    other=[r for r in p if r[3]==f and r[4] and abs(r[0]-b)<=100]
    if len(other)==1:
     dt.append(other[0][0]-t)
     ages.append(other[0][1])
  print(e,low,count,len(dt),stats(dt),sum(x>0 for x in dt),stats(ages),stats(cost),min(post),stats(post))
