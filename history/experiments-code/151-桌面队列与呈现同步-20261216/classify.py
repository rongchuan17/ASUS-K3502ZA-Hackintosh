from series import *
def classify(p):
 v,obs,ts,spans,d=sample(p)
 q=d.get('q6',{}).get('rows',[])
 ticks=[x[1] for x in q if x[2:4]==[0,1]]
 reads=[x[0] for x in obs]
 assert reads==sorted(reads)
 stamps=[x[2] for x in obs]
 assert stamps==sorted(stamps)
 starts=[x[0] for x in spans]
 links=[]
 for y in ts[1:]:
  i=bisect_left(starts,y-250);j=bisect_right(starts,y+250)
  if j-i==1:links.append((y,*spans[i]))
 out=[]
 for a,b in zip(v,v[1:]):
  t=a[5]*1e6
  if not 0<t<b[5]*1e6 or not max(reads[0],starts[0])+50000<t<min(reads[-1],spans[-1][1])-30000:continue
  if q and not q[0][1]+50000<t<q[-1][1]-30000:continue
  i=bisect_left(reads,t-8333)-1;j=bisect_right(reads,t)
  if max(obs[m+1][1]-obs[m][0] for m in range(i,j))>3000:continue
  stamp=stamps[j]
  gap=stamp<t-8333
  before=bisect_left(ticks,t)-bisect_left(ticks,t-8333)
  after=bisect_left(ticks,t+8333)-bisect_left(ticks,t)
  recent=[r for r in links if r[0]==stamp]
  status='unknown'
  if recent:
   end=recent[0][2]
   status='finished' if end<t else 'pending'
  active=any(s<=t<e for s,e,c in spans)
  nxt=ts[bisect_right(ts,t)]-t
  out.append((b[5]-a[5]>.0125,gap,status,before,after,active,nxt,t-b[10]*1e6))
 return out
def report(rs):
 for gap in (True,False):
  for lng in (True,False):
   group=[x for x in rs if x[:2]==(lng,gap)]
   if group:print(gap,lng,len(group),dict(collections.Counter(r[2] for r in group)),sum(r[3]==0 for r in group),sum(r[5] for r in group),*[round(st.median(r[i] for r in group),1) for i in (3,4,6,7)])
if __name__=='__main__':
 for paths in [sources()[:9],sys.argv[1:]]:
  allrows=[]
  for p in paths:
   r=classify(p);allrows.extend(r)
   print(p,len(r),sum(x[0] for x in r),sum(x[0] and x[1] for x in r),sum(x[1] for x in r))
  report(allrows)
