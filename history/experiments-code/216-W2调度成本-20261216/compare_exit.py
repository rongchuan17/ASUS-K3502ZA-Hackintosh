from reverse import *
import bisect
bb=ev[2];starts=[v[0] for v in bb if v[2]==1]
assert starts==sorted(starts)
def bcs(a):
 i=bisect.bisect_left(starts,a)
 return i<len(starts) and starts[i]-a<=100
def select(v):
 seq,x,a,b,t,u,pre,span,cost,h,s,y=v
 return y-s>=2000 and y-x>=1000 and pre>=100
A=[v for v in high if select(v) and v[2]<v[-1]-100 and bcs(v[2])]
B=[v for v in high if select(v) and abs(v[2]-v[-1])<=100 and not bcs(v[2])]
print('groups',len(A),len(B))
def match(tol,window):
 candidates=[]
 for i,a in enumerate(A):
  for j,b in enumerate(B):
   if a[9]!=b[9]:continue
   wall=abs(a[1]-b[1])
   rem=abs((a[11]-a[1])-(b[11]-b[1]))
   dur=abs((a[11]-a[10])-(b[11]-b[10]))
   if wall<=window and rem<=tol and dur<=tol:candidates.append((rem+dur,wall,i,j))
 ua=set();ub=set();r=[]
 for _,wall,i,j in sorted(candidates):
  if i in ua or j in ub:continue
  ua.add(i);ub.add(j)
  a=A[i];b=B[j]
  tail=(a[3]-a[11])-(b[3]-b[11])
  r.append([wall,(a[11]-a[1])-(b[11]-b[1]),a[6]-b[6],a[7]-b[7],a[5]-b[5],tail,a[8]-b[8]])
 describe(str((tol,window))+' dist rem entry span total exit-after-CCS cb',r)
 print('entry>1ms earlier',sum(v[2]<-1000 for v in r),'exit>1ms earlier',sum(v[4]<-1000 for v in r),'abs(tail)<500',sum(abs(v[5])<500 for v in r))
for tol,window in [(250,1000000),(500,1000000),(500,3000000),(1000,3000000)]:match(tol,window)
