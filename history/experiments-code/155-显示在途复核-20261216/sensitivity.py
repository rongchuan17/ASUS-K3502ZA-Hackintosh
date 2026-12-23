from timeline import *
for n in sys.argv[1:]:
 rows=extract(n)
 for lng in (False,True):
  z=[r for r in rows if r['long']==lng]
  print(n,lng,len(z))
  for k in (2,5,6):
   print('kind',k,'<=',*[sum(any(0<=u<bound for u in r[k]) for r in z) for bound in [7000,7500,8000,8200,8333,8500,9000,10000]])
  print('end match',sum(any(abs(u-r['dt'])<100 for u in r[6]) for r in z),'additional complete',sum(any(100<u<r['dt']-100 for u in r[6]) for r in z))
  print('prior submit',sum(any(-8333<u<0 for u in r[2]) for r in z))
