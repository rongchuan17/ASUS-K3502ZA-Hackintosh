from compare_exit import *
def robust(tol,window):
 pairs=[]
 for i,a in enumerate(A):
  for j,b in enumerate(B):
   if a[9]!=b[9]:continue
   dist=abs(a[1]-b[1])
   delta=abs((a[-1]-a[1])-(b[-1]-b[1]))
   span=abs((a[-1]-a[-2])-(b[-1]-b[-2]))
   if dist<=window and max(delta,span)<=tol:pairs.append((delta+span,dist,i,j))
 for label,ordered in [('offset',sorted(pairs)),('wall',sorted(pairs,key=lambda p:(p[1],p[0])))]:
  useda=set();usedb=set();table=[]
  for _,_,i,j in ordered:
   if i in useda or j in usedb:continue
   useda.add(i);usedb.add(j)
   a=A[i];b=B[j]
   assert a[0]!=b[0]
   table.append([a[6]-b[6],a[7]-b[7],a[5]-b[5],(a[3]-a[-1])-(b[3]-b[-1]),(a[-1]-a[1])-(b[-1]-b[1])])
  if table:print('exact',label,len(table),[round(median(v),1) for v in zip(*table)],sum(row[2]<-1000 for row in table))
robust(500,1000000)
