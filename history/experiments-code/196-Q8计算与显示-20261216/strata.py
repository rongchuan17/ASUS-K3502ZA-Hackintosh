from display import *
for path in sys.argv[1:]:
 d=json.load(open(path));a=display(d)
 for active in [0,1]:
  group=[v for v in a if bool(v[4])==active and not v[6]]
  for i,j in [(0,3500),(3500,4500),(4500,8333)]:
   z=[v for v in group if i<=v[2]<j]
   print(active,i,len(z),sum(v[1]>12500 for v in z))
 for early in [True,False]:
  z=[r for r in a if not r[6] and (r[2]<4500)==early]
  for sign in [False,True]:
   v=[r for r in z if bool(r[4])==sign]
   if v:print(early,sign,len(v),'first-last us',min(x[0] for x in v),max(x[0] for x in v),'median phase / completion / age-residual',median(x[2] for x in v),median(x[5] for x in v),median(x[3]-x[4] for x in v))
