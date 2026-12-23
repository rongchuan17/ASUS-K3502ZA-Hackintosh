from series import *
def gather(p):
 d=json.load(open(p.with_name(p.stem+'-after.json')))
 assert not d['issues'] and not d['rare']['faultCount'] and d['session']==json.load(open('boot.json'))['session']
 r=d['q6']['rows'];h=[i for i,x in enumerate(r) if x[2:4]==[0,1]]
 ts=[r[i][1] for i in h]
 w=d['trace']['intervals_us']
 v=[list(map(float,l.split())) for l in p.read_text().splitlines()]
 out=[]
 for a,b in zip(v,v[1:]):
  t=a[5]*1e6
  if not 0<t<b[5]*1e6 or not max(ts[0],w[0][1])+40000<t<ts[-1]-40000:continue
  j=bisect_left(ts,t);right=ts[j]
  z=r[h[j-1]:h[j]+1]
  if z[-1][0]-z[0][0]!=len(z)-1:continue
  empty=[x for x in z if x[4]=='empty' and x[1]>=t]
  credit=[x for x in z if x[4]=='no_credit_unprobed' and x[1]>=t]
  overlap=max([min(y,right)-max(x,t) for x,y,k,sat in w if k=='rcs' and not sat]+[0])
  out.append((b[5]-a[5]>.0125,right-t,len(empty),len(credit),max([x[1]-t for x in empty]+[0]),overlap,tuple(x[3] for x in empty),right-empty[-1][1] if empty else None))
 return out
for paths in [sorted(glob.glob('../14[4-7]-*/*.panel')+glob.glob('../150-*/*.panel')),sys.argv[1:]]:
 rows=[]
 for p in paths:
  if Path(p).stat().st_size:rows+=gather(Path(p))
 for y in [False,True]:
  for late in [False,True]:
   s=[r for r in rows if r[0]==y and (r[1]>2500)==late]
   x=[r[7] for r in s if r[7]!=None]
   print(y,late,len(s),'empty credit after2ms wait3ms',*[sum(r[i]>k for r in s) for i,k in [(2,0),(3,0),(4,2000),(5,3000)]],'median',st.median(x) if x else None,'bits',collections.Counter(k for r in s for k in r[6]).most_common(4))
