from prior import *
def occupied(spans):
 end=0;us=0
 for x,y in sorted(spans):
  us+=max(0,y-max(x,end));end=max(end,y)
 return us
def examine():
 spans=[list(jobs(ev[k])) for k in range(3)]
 groups=collections.defaultdict(list)
 for last,gap,dt,lead,phase,age,end,rem,cl,overlap,ideal in timeline():
  if dt<=0:continue
  p=last+dt
  intervals=[[(max(last,x),min(p,y)) for x,y,k in a if x<p and last<y] for a in spans]
  busy=[occupied(a) for a in intervals]
  total=occupied(sum(intervals,[]))
  fail=sum(last<t<p and k==5 for t,k in display_events)
  groups[dt>=8333].append([gap,dt,*busy,total,dt-total,fail])
 for k,v in groups.items():
  describe(str(k)+' gap,push,RCS,CCS,BCS,union,uncovered,failed',v)
  print('N uncovered >half, N any failed',sum(z[6]>z[1]*.5 for z in v),sum(z[7]>0 for z in v))
if __name__=='__main__':examine()
