import json,glob,statistics as st,collections,bisect
for kind in [2,3,4,6]:
 g=collections.defaultdict(list)
 for f in sorted(glob.glob('../177-*/*.panel')+glob.glob('*.panel')):
  r=[list(map(float,l.split())) for l in open(f)]
  dat=json.load(open(f[:-6]+'-after.json'))['q7']['display']
  a=sorted(t for _,t,k,c in dat['rows'] if k==kind)
  assert a[0]<r[23][5]*1e6 and a[-1]>r[167][5]*1e6
  for i in range(24,168):
   prev=r[i-1][5]*1e6;now=r[i][5]*1e6
   def near(t):
    j=bisect.bisect_left(a,t)
    return min(a[j-1:j+1],key=lambda y:abs(y-t))
   x=near(prev);y=near(now)
   g[now-prev>12500].append((x-prev,y-now, y-x, sum(x<t<y for t in a)))
 for k,v in g.items():
  x,y,dt,n=zip(*v)
  print(kind,k,len(v),'offset',round(st.median(y)),'within2ms',sum(abs(t)<2000 for t in y),'middle',collections.Counter(n),'large',sum(t>12500 for t in dt))
