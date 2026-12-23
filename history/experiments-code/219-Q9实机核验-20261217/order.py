"""Use callback-derived submit times for both engines, even when CSB entry is delayed."""
from reverse import *
from bisect import bisect_left,bisect_right
import statistics
chosen={v[0]:v for ss in ds for v in ss['choices']['rows']}
ends=[y for x,y,h in cs]
cc=[]
for s,t,cb in j['ccs']:
 hits=cs[bisect_left(ends,t-15):bisect_right(ends,t+1)]
 if len(hits)!=1:continue
 a,b,c=hits[0]
 if a>=s-1:cc.append((s,t,c,a,b))
assert len({i[-1] for i in cc})==len(cc)
heavy=collections.Counter(c for s,t,c,a,b in cc).most_common(1)[0][0]
print(tag,'ccs',len(cc),'dominant',heavy,'high',len(high))
def p50(z):return round(statistics.median(z))
rc=list(jobs(ev[0]))
def candidates(limit,clean):
 for seq,x,a,b,t,u,*_ in high:
  if chosen[seq][4]!=1:continue
  if not ev[1][0][0]<x<t<ev[1][-1][0]:continue
  hits=[v for v in cc if abs(v[0]-x)<=limit]
  if len(hits)!=1:continue
  s,y,c,ca,cb=hits[0]
  if abs(s-x)<=20 or c!=heavy or min(t,y)<=max(x,s):continue
  if sum(abs(v[1]-s)<=limit for v in high)!=1:continue
  start=min(s,x);finish=max(t,y)
  if clean:
   extra=sum(max(0,min(n,finish)-max(m,start)) for m,n,k in rc if n!=b and m<finish and n>start)
   extra+=sum(max(0,min(n,finish)-max(m,start)) for m,n,k in cs if n!=cb and m<finish and n>start)
   if extra>200:continue
  yield (x-s,t-start,y-start,finish-start,x,s,t,y,t-x,y-s)
def analyse(limit,clean,window=1000000):
 rows=list(candidates(limit,clean))
 A=[v for v in rows if v[0]>0];B=[v for v in rows if v[0]<0]
 possible=sorted((abs(p[4]-r[4]),abs(p[0]+r[0]),p,r) for p in A for r in B if abs(p[4]-r[4])<=window and abs(p[0]+r[0])<=250)
 used=set();pairs=[]
 for dt,dd,p,r in possible:
  if p in used or r in used:continue
  used.update((p,r));pairs.append((p,r))
 print('us',limit,'window',window,'clean',clean,'compute/render first',len(A),len(B),'pairs',len(pairs))
 for z in [A,B]:
  if z:print(' med offset,render,compute,both',*[p50(v[i] for v in z) for i in range(4)],'render ahead>100',sum(v[6]+100<v[7] for v in z))
 if pairs:
  print(' paired (render first - compute first),median and #negative',[(p50(r[i]-p[i] for p,r in pairs),sum(r[i]<p[i] for p,r in pairs)) for i in (1,2,3,8,9)])
for limit in [500,1500,3000]:
 for clean in (False,True):analyse(limit,clean)
analyse(1500,True,100000)
