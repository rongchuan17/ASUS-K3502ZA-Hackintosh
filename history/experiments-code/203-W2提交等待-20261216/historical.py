from activity import *
for p in ['159-*','183-*','198-*/fault']:
 ev=events(next(Path('..').glob(p))/'bcs-wake-source-v1.bin')
 r=list(jobs(ev[0]));c=list(jobs(ev[1]))
 print(p,'pairs',len(r),len(c))
 for eng,pairs in [(0,r),(1,c)]:
  raw=ev[eng]
  print('eng',eng,'sequence gaps',sum((a[1]+1)%6!=b[1] for a,b in zip(raw,raw[1:])), 'types',collections.Counter(i[2] for i in raw))
 for x,y,k in r:
  if y-x<2000:continue
  near=min(c,key=lambda v:abs(v[1]-x))
  print('RCS context, span, entry minus CCS end, CCS span (us)',k,round(y-x),round(x-near[1]),round(near[1]-near[0]))
 groups=collections.defaultdict(list)
 for x,y,k in r:
  for i,j,h in c:
   if j-i>=2000 and i<=x<j:
    groups[k].append((y-x,j-x,y-j))
 for k,v in sorted(groups.items()):
  print('overlap ctx',k,len(v),'medians RCS, residual, end offset',*[round(median(t),1) for t in zip(*v)],'finish earlier >100us',sum(z<-100 for _,__,z in v))
