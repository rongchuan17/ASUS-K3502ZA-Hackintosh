from reverse import *
from activity import records
import bisect
raw=records(sys.argv[1]+'/events.bin')
cticks=collections.defaultdict(list);rawrcs={}
for k in sorted(raw):
 r=raw[k];typ=r[1]
 if typ in (1030,1031,2088,2089,1032,1033,4500,4504,4505) or (typ==2080 and r[4]==0):cticks[typ].append(r[2]/1000)
 if typ==5070 and r[3]==0:rawrcs[r[2]/1000]=k
for r in cticks.values():r.sort()
def closest(times,v):
 i=bisect.bisect_left(times,v)
 return min(times[max(0,i-1):i+1],key=lambda w:abs(w-v))-v
def kind(z):
 x,a,b,s,y=z[1],z[2],z[3],z[-2],z[-1]
 if y-s>=2000:return 'early' if a<y-100 else 'near'
 if not any(x<cy and cx<b for cx,cy,h in cs):return 'free'
 return 'other'
groups=collections.defaultdict(list);hist=collections.defaultdict(collections.Counter)
for v in high:
 seq,x,a,b,t,u,pre,span,cost,h,s,y=v
 if pre<100:continue
 k=kind(v);idx=rawrcs[a]
 group=tuple(raw[j][1] for j in range(idx-2,idx+4) if j in raw)
 hist[k][group]+=1
 o=[closest(cticks[j],a) for j in (1030,1031,2088,2089,1032,1033,2080,4500)]
 groups[k].append(o+[pre,y-a,b-y])
for k,g in groups.items():
 print(k,hist[k].most_common(4))
 describe(k+' ring30 31 88 89 32 33 80 4500 pre remain tail',g)
 print('within100',*[sum(abs(z[i])<=100 for z in g) for i in range(8)])
 print('after88 before89',sum(-100<=z[2]<=0<=z[3]<=100 for z in g))
 print('within20 before/after ring30',sum(-20<=z[0]<=0 for z in g),sum(0<=z[0]<=20 for z in g))
 if k=='early':
  for sh in [-500,-200,-100,0,100,200,500]:
   print(sh,[sum(abs(closest(cticks[j],v[2]+sh))<=30 for v in high if v[6]>=100 and kind(v)==k) for j in (1030,1031,2088,2089,1032,1033,2080,4500)])
