import glob
from chain import *
def sample(files):
 out={};seen=set()
 for f in files:
  d=json.load(open(f))
  assert not d['issues'] and not d['rare']['faultCount']
  a=sorted((t,k) for _,t,k,c in d['q7']['display']['rows'])
  depth={};level=0
  for t,k in a:
   level+=(k==2)-(k==6)
   if k==6:depth[t]=level
  low=min(depth.values())
  times=sorted(depth);p=d['phase']['events']
  for x,y in zip(times,times[1:]):
   if x in seen or x<p[0][0] or depth[x]!=low or not 7500<y-x<18000:continue
   seen.add(x)
   sub=[t for t,k in a if x<t<y and k==2];check=[t for t,k in a if x<t<y and k==5]
   if not sub or not check or sub[0]-x>=8333:continue
   s,c=sub[0],check[0]
   matches=[(t,age) for t,age,cost,e,done,change in p if e=='rcs' and done and not change and age<16383 and -800<=t-age-s<=300]
   if len(matches)!=1:continue
   t,age=matches[0]
   out[x]=(y-x>12500,t-x,c-t,age,s-x)
 return out
if __name__=='__main__':
 for group in [sorted(glob.glob('../162-*/ambient*.json')),sorted(glob.glob('../17[5678]-*/*-after.json')),sys.argv[1:]]:
  g=sample(group)
  print(group[0],len(g))
  for late in (False,True):
   h=[r for r in g.values() if r[0]==late]
   if h:print(late,len(h),[st.median(x) for x in list(zip(*h))[1:]],sum(950<=r[2]<=1250 for r in h))
