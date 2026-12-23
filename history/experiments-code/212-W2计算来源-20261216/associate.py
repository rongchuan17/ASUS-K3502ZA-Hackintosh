from owners import *
from classify import *
owners,samples=load(tag)
times=defaultdict(list)
for t,k in changes(samples):times[k].append(t)
for v in times.values():v.sort()
def nearest(v,x):
 i=bisect_left(v,x)
 return min(v[max(0,i-1):i+1],key=lambda t:abs(t-x))-x
def report(kind,starts):
 for ctx,f in sorted(starts.items(),key=lambda p:-len(p[1])):
  if len(f)<12:continue
  rank=[]
  for k,v in times.items():
   offsets=[nearest(v,x) for x in f]
   close=[z for z in offsets if abs(z)<=250]
   if len(close)<3:continue
   rank.append((len(close),k,close))
  print(kind,ctx,len(f))
  for hits,k,close in sorted(rank,reverse=True)[:3]:
   v=times[k]
   shifts=[sum(abs(nearest(v,x+shift*1000))<=250 for x in f) for shift in range(-20,21) if shift]
   print(' ',k,owners[k],len(v),'hits,median,p10,p90',hits,round(median(close)),round(sorted(close)[len(close)//10]),round(sorted(close)[9*len(close)//10]),'shift med/max',median(shifts),max(shifts))
if __name__=='__main__':
 start=defaultdict(list)
 for k,z in rows:start[k[0]].append(z[1])
 report('rcs',start)
 start=defaultdict(list)
 ends=[y for x,y,h in cs]
 for x,y,cost in j['ccs']:
  hits=cs[bisect_left(ends,y-15):bisect_right(ends,y+1)]
  if len(hits)==1 and hits[0][0]>=x-1:start[hits[0][2]].append(x)
 report('ccs',start)
 start=defaultdict(list)
 for x,y,h in cs:start[h].append(x)
 report('ccs-active',start)
