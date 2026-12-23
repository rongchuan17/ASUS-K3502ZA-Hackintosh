from reverse import *
from activity import records
import bisect
m=records(sys.argv[1]+'/events.bin')
clock=collections.defaultdict(list)
for k in sorted(m):
 r=m[k]
 if r[1] in (4500,4501,4504,4505):clock[r[1]].append(r[2]/1000)
print([(k,len(v)) for k,v in clock.items()])
def nearest(z,t):
 i=bisect.bisect_left(z,t)
 return min(z[max(0,i-1):i+1],key=lambda v:abs(v-t))-t
for v in clock.values():v.sort()
bh=[v for v in ev[2] if v[2]==1]
bt=[v[0] for v in bh]
groups=collections.defaultdict(list)
for seq,x,a,b,t,u,pre,span,cost,ctx,s,y in high:
 if y-s<2000 or pre<100:continue
 i=bisect.bisect_left(bt,a)
 if i>=len(bt):continue
 entry=bt[i]
 name='early' if a<y-100 else 'close'
 kind='paired' if entry-a<=100 else 'other'
 groups[name,kind].append([pre,y-x,b-y,entry-a,*[nearest(clock[k],a) for k in (4500,4504,4505)],bh[i][3],u])
for k,v in groups.items():
 describe(str(k)+' pre rem tail Bentry B0 B4 B5 ctx age',v)
 print('B0 before,after within100',sum(-100<=z[4]<0 for z in v),sum(0<=z[4]<=100 for z in v),'ctx',collections.Counter(z[7] for z in v).most_common(6),'tail<1ms',sum(z[2]<1000 for z in v))
