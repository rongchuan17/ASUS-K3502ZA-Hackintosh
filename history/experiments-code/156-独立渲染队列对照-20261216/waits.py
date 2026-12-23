from depth import *
def metrics(n):
 v=[list(map(float,l.split())) for l in open(n+'.panel')]
 assert all(x[6]==4 for x in v)
 ticks=[float(l.split()[1]) for l in open(n+'.display') if l.startswith('T ')]
 print(n,len(ticks),len(v))
 for j in [0,1,2,3,4]:
  g=collections.defaultdict(list)
  for i in range(5,len(v)-6):
   a,b=v[i:i+2]
   if not 0<a[5]<b[5]:continue
   x=v[i+j]
   g[b[5]-a[5]>.0125].append([(x[1]-x[0])*1e3,(x[7]-x[1])*1e3,(x[7]-x[0])*1e3,(x[2]-x[7])*1e3,(x[8]-x[2])*1e3,(a[5]-b[10])*1e3,(x[5]-x[2])*1e3])
  for k,r in sorted(g.items()):
   print(n,j,k,len(r),*[round(st.median(v),3) for v in zip(*r)])
for n in sys.argv[1:]:metrics(n)
