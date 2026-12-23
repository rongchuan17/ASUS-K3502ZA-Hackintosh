from chain import *
def jobs(n):
 d=json.load(open(n+'-after.json')); assert not d['issues']
 r=[list(map(float,l.split())) for l in open(n+'.panel')]
 a=sorted((t,k) for _,t,k,c in d['q7']['display']['rows'])
 q=d['q8']; p=d['phase']['events']
 assert all(b[0]==a[0]+1 for a,b in zip(q,q[1:]))
 depth={};level=0
 for t,k in a:
  level+=(k==2)-(k==6)
  if k==6:depth[t]=level
 times=[min(depth,key=lambda t:abs(t-row[5]*1e6)) for row in r[23:120]]
 assert all(abs(t-row[5]*1e6)<100 for t,row in zip(times,r[23:120]))
 for x,y in zip(times,times[1:]):
  if depth[x]!=min(depth.values()) or x<max(q[0][1],p[0][0]) or y>q[-1][1]:continue
  sub=[t for t,k in a if x<t<y and k==2];check=[t for t,k in a if x<t<y and k==5]
  if not sub or not check or sub[0]-x>=8333:continue
  s,c=sub[0],check[0]
  matches=[t for t,age,cost,e,done,change in p if e=='rcs' and done and not change and age<16383 and -800<=t-age-s<=300]
  if len(matches)!=1:continue
  t=matches[0]
  if not any(v==t for _,v,*_ in q):continue
  extra=[(v,age) for _,v,age,cb,ch in q if t<v<c and age!=None and not ch]
  if not extra:continue
  v,age=max(extra,key=lambda z:z[1])
  app=min(abs(row[4]*1e6-v) for row in r)
  k=d["q6"]["rows"]; picks=[(m-(v-age),tier,bit) for _,m,tier,bit,reason,*_ in k if reason=="attempt" and abs(m-(v-age))<=70]
  pushes=[m for _,m,*_ in d["q7"]["push"]["rows"] if m<=v-age]
  yield len(picks),tuple((a,b) for _,a,b in picks),v-age-max(pushes) if pushes else None,age,c-v
for n in sys.argv[1:]:
 h=list(jobs(n));print(n,collections.Counter(r[1] for r in h))
 p=[r[2] for r in h if r[2]!=None]
 if p:print('push age',len(p),st.median(p),sum(x<=100 for x in p))
