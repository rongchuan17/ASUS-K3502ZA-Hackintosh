import json,glob,collections,statistics as st,bisect
def windows():
 for f in sorted(glob.glob('../17[5678]-*/*.panel')):
  r=[list(map(float,l.split())) for l in open(f)]
  d=json.load(open(f[:-6]+'-after.json'))
  assert not d['issues'] and not d['rare']['faultCount']
  disp=d['q7']['display']['rows']
  assert all(y[0]==x[0]+1 for x,y in zip(disp,disp[1:]))
  a=sorted((t,k) for _,t,k,c in disp)
  level=0;depth={}
  for t,k in a:
   level+=(k==2)-(k==6)
   if k==6:depth[t]=level
  low=min(depth.values())
  sets={kind:sorted(t for t,k in a if k==kind) for kind in range(2,7)}
  ph=d['phase']['events']
  e=sorted(t for t,age,cost,eng,done,changed in ph if eng=='rcs' and done)
  pick=d['q6']['rows']
  push=d['q7']['push']['rows']
  def near(v,t):return min(v,key=lambda x:abs(t-x))
  for i in range(24,120 if '175-' in f else 184 if '176-' in f else 168):
   prev=r[i-1][5]*1e6;now=r[i][5]*1e6
   x=near(sets[3],prev);y=near(sets[3],now)
   assert abs(x-prev)<100 and abs(y-now)<100 and ph[0][0]<x
   if depth[near(sets[6],prev)]!=low:continue
   sub=next(t for t in sets[2] if t>x);chk=next(t for t in sets[5] if t>x)
   assert x<sub<y and x<chk<y
   yield f,i,now-prev>12500,x,sub,chk,e,pick,push,d
if __name__=='__main__':
 seen=collections.Counter()
 for f,i,late,x,s,c,e,p,u,d in windows():
  if s-x>6000 or seen[late]>=5:continue
  seen[late]+=1
  print(late,s-x,c-x,'RCS',[t-x for t in e if x-500<t<x+14000],'pick',[(t-x,b) for _,t,_,b,r,*_ in p if r=='attempt' and x-500<t<x+14000])
