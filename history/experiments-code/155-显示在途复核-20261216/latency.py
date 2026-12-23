from depth import *
for paths in [sorted(glob.glob('../154-*/[abd].panel')),sys.argv[1:]]:
 groups=collections.defaultdict(list)
 for path in paths:
  n=path[:-6];rs=events(n)
  v=[list(map(float,l.split())) for l in open(path)]
  pairs={round(a[5]*1e6):(a,b) for a,b in zip(v,v[1:]) if 0<a[5]<b[5]}
  for lng,k,sub,check,dep,m,prior,t in rs:
   a,b=pairs[t]
   groups[lng,k].append([(a[5]-a[2])*1000,(a[5]-a[0])*1000,(a[5]-b[10])*1000,(b[5]-b[2])*1000,(b[5]-b[0])*1000,(b[2]-a[2])*1000])
 for k,v in sorted(groups.items()):print(k,len(v),'next ready',sum(x[2]>0 for x in v),'medians',*[round(st.median(c),3) for c in zip(*v)])
