from ambient import *
def all_events(files):
 out={}
 for f in files:
  d=json.load(open(f))
  assert not d['issues'] and not d['rare']['faultCount']
  q=d['q8'];p=d['phase']['events']
  assert all(b[0]==a[0]+1 for a,b in zip(q,q[1:]))
  known={t:age for t,age,cost,e,done,ch in p if e=='rcs' and done and not ch and age<16383}
  runs=[(v-(age if age is not None else known[v]),v) for _,v,age,cb,ch in q if not ch and (age is not None or v in known)]
  a=sorted((t,k) for _,t,k,c in d['q7']['display']['rows'])
  level=0;depth={}
  for t,k in a:
   level+=(k==2)-(k==6)
   if k==6:depth[t]=level
  times=sorted(depth);low=min(depth.values())
  for x,y in zip(times,times[1:]):
   if x in out or depth[x]!=low or x<max(q[0][1],p[0][0]) or y>q[-1][1] or not 7500<y-x<18000:continue
   sub=[t for t,k in a if x<t<y and k==2];check=[t for t,k in a if x<t<y and k==5]
   if not sub or not check or sub[0]-x>=8333:continue
   s,c=sub[0],check[0]
   hits=[(u,v) for u,v in runs if -800<=u-s<=300]
   age=None;lag=None
   if len(hits)==1:
    u,v=hits[0];age=v-u;lag=c-v
   out[x]=(s-x,y-x>12500,age,lag)
 return out
def summary(g):
 for l,h in [(0,3500),(3500,4500),(4500,5500),(5500,8333)]:
  for label,cond in [('all',lambda a:True),('short',lambda a:a!=None and a<2000),('long',lambda a:a!=None and a>=2000),('ambiguous',lambda a:a==None)]:
   z=[v for v in g.values() if l<=v[0]<h and cond(v[2])]
   if z:print(l,label,len(z),sum(r[1] for r in z),st.median([r[3] for r in z if r[3]!=None] or [0]))
if __name__=='__main__':summary(all_events(sys.argv[1:]))
