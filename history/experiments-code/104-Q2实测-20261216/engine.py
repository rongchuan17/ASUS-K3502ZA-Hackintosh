from pathlib import Path
import statistics as st,json,collections,bisect
for p in sorted(Path('.').rglob('?C.ws')):
 a,b=[json.loads(p.with_name(p.stem+'-'+k+'.json').read_text()) for k in ['before','after']]
 assert not a['issues'] and not b['issues'] and a['session']==b['session']
 start,stop=[x['trace']['snapshot_ns'] for x in (a,b)]
 ev=[(x*1000,y*1000,k) for x,y,k,sat in b['trace']['intervals_us'] if not sat and start<y*1000<=stop]
 count=b['trace']['count']-a['trace']['count']
 print(p,'events',count,len(ev),collections.Counter(k for x,y,k in ev))
 q=collections.defaultdict(list)
 for line in p.read_text().splitlines():
  if line.startswith('START '):lo=int(line.split()[2])
  if line.startswith('END '):hi=int(line.split()[1])
  if line.startswith('Q '):
   _,o,k,t,g=line.split()
   q[k].append((int(t),int(g)))
 assert start<lo<hi<stop and min(x for x,y,k in ev)<lo
 v=max(q.values(),key=lambda vs:len(set(t for t,g in vs)))
 stamps=sorted(set(t for t,g in v))
 delta=collections.defaultdict(list)
 for (t,g),(u,h) in zip(v,v[1:]):
  if t==u and h>g:delta[t].append(h-g)
 fmt=lambda z:round(z/1e6,3)
 for eng in ('rcs','ccs','bcs'):
  z=[(x,y) for x,y,k in ev if k==eng and lo+20e6<x<hi-20e6]
  if not z:continue
  def near(x):return min(stamps,key=lambda t:abs(t-x))
  print(eng,len(z),'start +/-250us',[(s,sum(abs(near(x+s*1000)-x-s*1000)<=250000 for x,y in z)) for s in (-16666,-8333,-4000,0,4000,8333,16666)])
  print('nearest start minus submit ms',*[fmt(v) for v in st.quantiles([x-near(x) for x,y in z],n=4)] if len(z)>1 else [])
  pairs=[(x-near(x),y-x,delta[near(x)][0]) for x,y in z if abs(x-near(x))<=250000 and len(delta[near(x)])==1]
  if pairs:print('paired',len(pairs),'median lag, duration, gpu increment, abs diff',*[fmt(st.median(col)) for col in zip(*pairs)],fmt(st.median(abs(d-g) for _,d,g in pairs)))
