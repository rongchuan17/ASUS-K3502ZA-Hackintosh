import json,sys,statistics as st,collections
def examine(n,seen):
 d=json.load(open(n+'.json'))
 assert not d['issues'] and not d['rare']['faultCount']
 a=sorted((t,k) for _,t,k,c in d['q7']['display']['rows'])
 q=d['q8']; p=d['phase']['events']
 assert all(b[0]==a[0]+1 for a,b in zip(q,q[1:]))
 depth={};level=0
 for t,k in a:
  level+=(k==2)-(k==6)
  if k==6:depth[t]=level
 low=min(depth.values())
 times=sorted(depth)
 if n.endswith('-after'):
  r=[list(map(float,l.split())) for l in open(n[:-6]+'.panel')]
  times=[min(depth,key=lambda t:abs(t-row[5]*1e6)) for row in r[23:120]]
  assert all(abs(t-row[5]*1e6)<100 for t,row in zip(times,r[23:120]))
  assert all(y>x and not any(x<t<y for t in depth) for x,y in zip(times,times[1:]))
 out=[]
 for x,y in zip(times,times[1:]):
  if depth[x]!=low or x<max(q[0][1],p[0][0]) or y>q[-1][1]:continue
  sub=[t for t,k in a if x<t<y and k==2];check=[t for t,k in a if x<t<y and k==5]
  if not sub or not check or sub[0]-x>=8333:continue
  s,c=sub[0],check[0]
  matches=[t for t,age,cost,e,done,change in p if e=='rcs' and done and not change and age<16383 and -800<=t-age-s<=300]
  if len(matches)!=1:continue
  t=matches[0]
  if not any(v==t for _,v,*_ in q):continue
  nexts=[(v,age,cb,ch) for _,v,age,cb,ch in q if t<v<c+200]
  if x in seen:continue
  seen.add(x)
  out.append((y-x>12500,t-x,c-t,[(v-t,age,c-v,ch) for v,age,cb,ch in nexts]))
 print(n,len(times)-1,q[-1][0],len(out))
 return out
if __name__=='__main__':
 seen=set();rows=sum([examine(n,seen) for n in sys.argv[1:]],[])
 for late in [0,1]:
  a=[r for r in rows if r[0]==late]
  print('late',late,len(a),collections.Counter(len(r[3]) for r in a))
  for r in a[:6]:print(r)
