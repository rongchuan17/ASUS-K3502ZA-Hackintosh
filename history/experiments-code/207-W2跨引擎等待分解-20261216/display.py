from coupled import *
def display(d):
 jobs=extract(d);ccs=jobs['ccs']
 if not ccs:return []
 lo=min(x for x,y,k in ccs);hi=max(y for x,y,k in ccs)
 q=d['q6']['rows'];a=d['q7']['display']['rows'];p=d['q7']['push']['rows']
 for z in [q,a,p]:assert all(x[0]+1==y[0] for x,y in zip(z,z[1:]))
 seq=sorted((t,k) for _,t,k,c in a)
 depth={};n=0
 for t,k in seq:
  n+=(k==2)-(k==6)
  if k==6:depth[t]=n
 out=[]
 for x,y in zip(depth,list(depth)[1:]):
  if not max(lo,q[0][1],p[0][1])<=x<y<=min(q[-1][1],p[-1][1],hi):continue
  sub=[t for t,k in seq if x<t<y and k==2]
  if not sub or sub[0]-x>=8333:continue
  r=[(s,t) for s,t,c in jobs['rcs'] if -800<=s-sub[0]<=300]
  if len(r)!=1:continue
  s,t=r[0]
  sel=[v for v in q if abs(v[1]-s)<=70]
  if len(sel)!=1 or sel[0][2:4]!=[0,1]:continue
  at=[j-s for i,j,_ in ccs if i<=s<j]
  if len(at)>1:continue
  rem=at[0] if at else 0
  out.append((x,y-x,s-x,t-s,rem,t-x,depth[x]-min(depth.values()),t-x-rem))
 return out
if __name__=='__main__':
 for name in sys.argv[1:]:
  d=json.load(open(name));rows=display(d);print(name,len(rows))
  for mode in ['all','low','same']:
   for flag in [True,False]:
    v=[r for r in rows if bool(r[4])==flag and (mode=='all' or (r[6]==0 and (mode=='low' or 7500<=r[1]<=18000)))]
    if v:print(mode,flag,len(v),'late',sum(r[1]>12500 for r in v),'cross',sum(r[5]>=8333 for r in v),'shift',sum(r[7]<8333<=r[5] for r in v),'median dt start age residual end',*[median(t) for t in list(zip(*v))[1:6]])
