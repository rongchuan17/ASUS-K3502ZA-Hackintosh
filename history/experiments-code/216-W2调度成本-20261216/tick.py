from reverse import *
import bisect
bb=ev[2];ticks=[r[0] for r in bb]
assert ticks==sorted(ticks)
for label,kind in [('early',True),('late',False)]:
 r=[];hist=collections.Counter()
 for seq,x,a,b,t,u,pre,span,cost,ctx,s,y in high:
  if y-s<2000 or (a<y-100)!=kind or pre<100:continue
  i=bisect.bisect_left(ticks,a);j=bisect.bisect_left(ticks,x+50)
  if not (i>0 and max(i,j)<len(bb)):continue
  p,n=bb[i-1],bb[i];l=bb[j]
  z=min((p,n),key=lambda w:abs(w[0]-a))
  hist['prev' if z[0]<a else 'next',z[2],abs(z[0]-a)<100]+=1
  r.append([pre,a-y,p[0]-a,n[0]-a,l[0]-a,l[0]-x,y-x,u-(y-x)])
 describe(label+' pre, entry-end, prev, next,first, first-submit, remainder, tail',r)
 print(hist,'first+-100',sum(abs(v[4])<=100 for v in r),'first earlier',sum(v[4]<-100 for v in r))
