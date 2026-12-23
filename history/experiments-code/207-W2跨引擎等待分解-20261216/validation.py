from classify import *
for k in [7,15,266]:
 v=[(a,b) for a,b,ctx in jobs(ev[0]) if ctx==k]
 groups=collections.Counter()
 for a,b in v:
  contained=[(s,t,z) for s,t,z in cs if s<=a<t and t-s>=2000]
  if not contained:continue
  s,t,z=contained[0]
  groups['exit early' if b<t-100 else 'close' if b<=t+100 else 'short tail' if b<=t+2000 else 'long tail']+=1
 print('CSB only',k,len(v),groups)
for k in (7,15,266):
 g=[v for key,v in rows if key[0]==k and v[-1]-v[-2]>=2000]
 for residual in (0,1000,3000,5000):
  v=[r for r in g if r[-1]-r[1]>=residual]
  if not v:continue
  print(k,residual,len(v),'age<2ms',sum(r[5]<2000 for r in v),'entry before CCS end>100',sum(r[2]<r[-1]-100 for r in v),'late>2ms',sum(r[3]>r[-1]+2000 for r in v))
