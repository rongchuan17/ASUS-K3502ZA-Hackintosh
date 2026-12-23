from frame import rows,st,collections,Path,bisect
queues={}
for gn,load,gap,wait,j,a,f,z in rows:
 if gn in queues:continue
 g,n=gn
 q=collections.defaultdict(list)
 for l in (next(Path('..').glob(str(g)+'-*'))/(n+'.ws')).read_text().splitlines():
  if l.startswith('Q '):
   _,o,k,t,v=l.split()
   q[k].append((int(t)/1000,int(v)/1000,int(o)/1000))
 v=max(q.values(),key=lambda x:len(set(y[0] for y in x)))
 ds=collections.defaultdict(list)
 for (x,h,o),(y,i,p) in zip(v,v[1:]):
  if x==y and i>h:ds[x].append(i-h)
 queues[gn]=(sorted(set(r[0] for r in v)),ds,v[0][2],v[-1][2])
data=[]
for gn,load,gap,wait,j,a,f,z in rows:
 t,ds,left,right=queues[gn]
 s=a[5]
 if not left+50000<s<right-20000:continue
 data.append((gn,load,gap>12500,s,t,ds,wait,z[4],z[10]))
for mode in [0,1]:
 for long in [False,True]:
  x=[r for r in data if r[2]==long and (not mode or r[1])]
  print('loadOnly',mode,'long',long,len(x),'GPU finished',sum(r[7]<r[3] for r in x),'handler finished',sum(r[8]<r[3] for r in x))
  for k in range(-4,2):
   stamps=[]
   for gn,_,_,s,t,ds,wait,_,_ in x:
    a=s+k*8333
    stamps.append([(v-a,ds[v][0] if len(ds[v])==1 else None) for v in t[bisect.bisect_left(t,a):bisect.bisect_left(t,a+8333)]])
   costs=[v for z in stamps for _,v in z if v]
   starts=[u for z in stamps for u,_ in z]
   if starts and costs:print(k,'empty%',round(100*sum(not z for z in stamps)/len(x),1),'start',round(st.median(starts)),'gpu',len(costs),round(st.median(costs)))
quality={}
for gn in queues:
 g,n=gn
 lines=(next(Path('..').glob(str(g)+'-*'))/(n+'.ws')).read_text().splitlines()
 r=collections.defaultdict(list)
 for l in lines:
  if l.startswith('R '):
   _,a,b,k,t,gpu=l.split()
   if int(t)>0:r[k].append((int(a)/1000,int(b)/1000,int(t)/1000))
 obs=max(r.values(),key=lambda l:len(set(x[2] for x in l)))
 assert sorted(set(x[2] for x in obs))==queues[gn][0]
 quality[gn]=([x[0] for x in obs],obs)
for k in (-3,-2,-1,0):
 for lng in [False,True]:
  gaps=[]
  for gn,load,long,s,t,ds,wait,_,_ in data:
   if long!=lng:continue
   a=s+k*8333;b=a+8333
   u,obs=quality[gn]
   i=bisect.bisect_left(u,a)-1;j=bisect.bisect_right(u,b)
   if i<0 or j>=len(obs) or max(obs[m+1][1]-obs[m][0] for m in range(i,j))>3000:continue
   p=bisect.bisect_left(t,a)
   if p==0 or p==len(t):continue
   gaps.append((t[p]>=b,t[p]-t[p-1],load,gn,obs[j][2]<a))
  print('covered',k,lng,len(gaps),'empty',sum(g[0] for g in gaps),'previous still last',sum(g[4] for g in gaps),'load',sum(g[2] for g in gaps),sum(g[2] and g[0] for g in gaps),'gap median',round(st.median(g[1] for g in gaps)))
for k in [-2,-1,0]:
 for mode in [False,True]:
  for lng in [False,True]:
   c=collections.Counter()
   waits=[]
   for gn,load,long,s,t,ds,wait,_,_ in data:
    if long!=lng or (mode and not load):continue
    a=s+k*8333;b=a+8333
    u,obs=quality[gn]
    i=bisect.bisect_left(u,a)-1;j=bisect.bisect_right(u,b)
    if i<0 or j>=len(obs) or max(obs[m+1][1]-obs[m][0] for m in range(i,j))>3000:continue
    c['frames']+=1
    if obs[j][2]>=a:continue
    c['gap']+=1
    stamp=obs[j][2]
    r,g=queues[gn][0],queues[gn][1]
    if len(g[stamp])!=1:continue
    if gn not in globals().get('updates',{}): 
     if 'updates' not in globals():updates={}
     group,n=gn
     raw=[l.split() for l in (next(Path('..').glob(str(group)+'-*'))/(n+'.ws')).read_text().splitlines() if l.startswith('Q ')]
     seq=collections.defaultdict(list)
     for _,o,key,tm,amt in raw:seq[key].append((int(o)/1000,int(tm)/1000,int(amt)))
     v=max(seq.values(),key=lambda z:len(set(x[1] for x in z)))
     updates[gn]={ts:o for (o0,t0,h0),(o,ts,h) in zip(v,v[1:]) if t0==ts and h>h0}
    tm=updates[gn][stamp]
    waits.append(b-tm)
    c['early' if tm<=a else 'within' if tm<=b else 'late']+=1
   print('accounting',k,mode,lng,dict(c),round(st.median(waits)) if waits else None)
for lng in (False,True):
 z=[]
 for gn,load,long,s,t,ds,wait,_,_ in data:
  if long!=lng:continue
  a=s-8333;b=s
  u,obs=quality[gn]
  i=bisect.bisect_left(u,a)-1;j=bisect.bisect_right(u,b)
  if i<0 or j>=len(obs) or max(obs[m+1][1]-obs[m][0] for m in range(i,j))>3000:continue
  stamp=obs[j][2]
  if stamp>=a or len(ds[stamp])!=1:continue
  tm=updates[gn][stamp]
  pos=bisect.bisect_right(t,stamp)
  if pos>=len(t) or t[pos]<=tm:continue
  z.append((load,ds[stamp][0],b-tm,t[pos]-b,t[pos]-tm,gn))
 for m in (False,True):
  v=[x for x in z if not m or x[0]]
  print('next',lng,m,len(v),[round(st.median(x[k] for x in v)) for k in range(1,5)],sum(x[4]>8333 for x in v))
