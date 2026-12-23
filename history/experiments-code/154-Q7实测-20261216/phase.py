from series import *
rows=[]
for p in sys.argv[1:]:
 v,obs,ts,spans,d=sample(p)
 q=d['q6']['rows']
 assert all(r[1]<=s[1] for r,s in zip(q,q[1:]))
 h=[r[1] for r in q if r[2:4]==[0,1]]
 def matches(shift):
  return sum(any(abs(u-t-shift)<250 for u in h) for t in stamps)
 stamps=[t for t in ts if h[0]+5000<t<h[-1]-5000]
 print(p,len(stamps),*[matches(shift) for shift in (-4000,0,4000)])
 times=[r[0] for r in obs]
 for a,b in zip(v,v[1:]):
  t=a[5]*1e6
  if not 0<t<b[5]*1e6 or not max(h[0],times[0])+50000<t<min(h[-1],times[-1])-40000:continue
  i=bisect_left(times,t-8333)-1;j=bisect_right(times,t+8333)
  if max(obs[m+1][1]-obs[m][0] for m in range(i,j))>3000:continue
  pos=bisect_left(h,t)
  first=h[pos];last=h[pos-1]
  between=[r for r in q if last<r[1]<first]
  empty=[r[1] for r in between if r[4]=='empty']
  adjacent=[s for s in ts if t<=s<t+8333]
  rows.append((b[5]-a[5]>.0125,p,first-t,t-last,first-last,len(empty),first-max(empty or [last]),ts[bisect_left(ts,t)]-t,len(adjacent),sum(1 for s in adjacent if any(abs(s-u)<250 for u in h)),sum(r[4]=='no_credit_unprobed' for r in between)))
for p in sys.argv[1:]+['all']:
 for l in (False,True):
  s=[r for r in rows if (p=='all' or p==r[1]) and r[0]==l]
  if not s:continue
  print(p,l,len(s),'first last gap empties lastEmpty nextStamp stampCount paired',*[round(st.median(x),1) for x in list(zip(*s))[2:10]],'noStamp lateFirst noCredit',sum(r[8]==0 for r in s),sum(r[2]>2500 for r in s),sum(r[10]>0 for r in s))
