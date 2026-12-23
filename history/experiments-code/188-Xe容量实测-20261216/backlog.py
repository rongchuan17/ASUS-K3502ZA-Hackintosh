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
  def near(timestamp):
   rows=[r for r in d['choices']['rows'] if abs(r[1]-timestamp)<=70]
   if len(rows)==1:return rows[0]
  first=next(when-length for when,length,cost,engine,done,chg in p if when==t and engine=='rcs' and done and not chg)
  left,right=near(first),near(v-age)
  if not left or not right:continue
  pushes=[u for _,u,*_ in d['q7']['push']['rows'] if first<u<=v-age]
  yield (tuple(left[2:]),tuple(right[2:]),right[0]-left[0],len(pushes),v-age-t,age,c-v,app,(pushes[0]-first if pushes else -1),s-first)
for n in sys.argv[1:]:
 h=list(jobs(n));print(n,len(h))
 print(collections.Counter(r[:4] for r in h).most_common(5))
 if h: print([st.median(v) for v in list(zip(*h))[4:]])
