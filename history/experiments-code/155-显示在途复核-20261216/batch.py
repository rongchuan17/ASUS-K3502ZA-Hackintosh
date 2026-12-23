from depth import *
groups=collections.defaultdict(list)
for n in sys.argv[1:]:
 d=json.load(open(n+'-after.json'))
 seq=sorted((t,k) for i,t,k,c in d['q7']['display']['rows'] if k in (2,6))
 ticks=[x[0] for x in seq];s=lo=0;dep=[]
 for t,k in seq:
  s+=1 if k==2 else -1;lo=min(lo,s);dep.append(s-lo)
 frames=sorted(set(float(l.split()[5])*1e6 for l in open(n+'.panel') if float(l.split()[5])>0))
 rows=[list(map(int,l.split())) for l in open(n+'.txt')]
 for i in range(1,13):
  a=[x for x in rows if x[0]==i];x=a[0];k=1<<x[1]
  t=x[4]/1000
  assert frames[0]<t-33333<t+33333<frames[-1] and ticks[0]<t-33333<t+33333<ticks[-1]
  j=bisect_left(ticks,t)-1
  gaps=[l+8333-t for l,r in zip(frames,frames[1:]) if r-l>12500]
  val=(dep[j],sum(-33333<=x<0 for x in gaps),sum(0<=x<33333 for x in gaps),sum(0<=l-t<33333 and r-l>12500 for l,r in zip(frames,frames[1:])),(x[12]-x[4])/1e6)
  groups[k].append(val)
for k,z in sorted(groups.items()):
 print(k,'pre/post/start',*[sum(x[i] for x in z) for i in (1,2,3)],'by depth n/gaps',[(i,sum(x[0]==i for x in z),sum(x[2] for x in z if x[0]==i)) for i in range(3)])
