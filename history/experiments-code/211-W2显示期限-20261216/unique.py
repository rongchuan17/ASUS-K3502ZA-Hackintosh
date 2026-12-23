from associate import *
for key in sorted(set(k for k,z in rows if k[0]==7)):
 f=[z[1] for k,z in rows if k==key]
 hit=Counter()
 seen=set()
 for x in f:
  m=[(k,t) for k,v in times.items() for t in v[bisect_left(v,x-250):bisect_right(v,x+250)]]
  if len(m)==1:
   hit[m[0][0]]+=1;seen.add(m[0])
 print(key,len(f),hit,len(seen))
