from depth import *
def report(n):
 v=[list(map(float,l.split())) for l in open(n+'.panel')][5:-5]
 assert len(v)>100 and all(r[6]==4 and r[0]<=r[1]<=r[7]<=r[2]<=r[8] for r in v)
 assert all(a[8]<=b[1] for a,b in zip(v,v[1:]))
 a,b=v[0][1],v[-1][8]
 busy=sum(x[8]-x[1] for x in v)/(b-a)
 wait=sum(x[7]-x[1] for x in v)/(b-a)
 ticks=[float(l.split()[1]) for l in open(n+'.display') if l.startswith('T ')]
 delays=[]
 for t in ticks:
  if not a<t<b:continue
  j=bisect_right([x[1] for x in v],t)-1
  delays.append(max(v[j][8]-t,0)*1000)
 print(n,'queue busy%, acquisition%, ticks during draw%, residual ms median, p95',round(busy*100,1),round(wait*100,1),round(100*sum(d>0 for d in delays)/len(delays),1),round(st.median(delays),3),round(sorted(delays)[int(.95*len(delays))],3))
for n in sys.argv[1:]:report(n)
