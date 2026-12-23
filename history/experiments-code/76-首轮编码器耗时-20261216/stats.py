from pathlib import Path
import math,struct,json
def stats(a):
 b=sorted(a)
 return [len(b),*[round(b[math.ceil(q*len(b))-1],2) for q in (.5,.95,.99,1)],sum(x>12.5 for x in b),sum(x>25.1 for x in b),sum(x>50 for x in b)]
for p in sorted(Path('.').glob('[012]B.txt')):
 n=p.stem
 if not p.stat().st_size:continue
 raw=[list(map(float,l.split())) for l in p.read_text().splitlines()]
 assert all(x[-1]==4 for x in raw)
 lo,hi=raw[0][0]+.7,raw[-1][0]-.2
 if n[1]!='I':
  z=Path(n+'-dual.bin').read_bytes()
  assert struct.unpack_from('<5I',z)==(0x31444352,1,72,8,800)
  rows=list(struct.iter_unpack('<9Q',z[20:]))
  assert len(rows)==6400 and all(0<a<=b<=c<=d<=done and a<=gs<=ge<=cs<=ce<=done and c<=cs for a,b,c,d,gs,ge,cs,ce,done in rows)
  lo=max(rows[j*800][0] for j in range(8))/1e9;hi=min(rows[(j+1)*800-1][3] for j in range(8))/1e9
  assert 'errors=0 wrong=0' in Path(n+'-dual.log').read_text()
 a=[x for x in raw if lo<=x[5]<=hi]
 assert all(x[5]<y[5] for x,y in zip(a,a[1:]))
 print(n,round(hi-lo,3),'missing',sum(x[5]<=0 and lo<=x[2]<=hi for x in raw),'display',stats([(v[5]-u[5])*1000 for u,v in zip(a,a[1:])]))
 print('p95/max dispatch encode wait gpu show',*[stats([(x[j+1]-x[j])*1000 for x in a])[2:5:2] for j in range(5)])
 for u,v in zip(a,a[1:]):
  if v[5]-u[5]>.05:print('gap ms',round((v[5]-u[5])*1000,2),'stage changes',*[round((y-x)*1000,1) for x,y in zip(u,v)])
 b=[x for x in raw if x[5]>0 and x[0]>=raw[0][0]+.6]
 print('whole',stats([(v[5]-u[5])*1000 for u,v in zip(b,b[1:])]),'unshown',sum(x[5]<=0 and x[0]>=raw[0][0]+.6 for x in raw))
 before,after=[json.loads(Path(n+'-'+tag+'.json').read_text()) for tag in ('before','after')]
 assert not before['issues'] and not after['issues']
 print('delta',*[after['counters'][k]-before['counters'][k] for k in ['perf-rb-submits-'+s for s in ('rcs','ccs','bcs')]+['rcs-q-past-tail','rcs-q-no-progress','bcs5-count']])
 if n[1]!='I':
  first=min(x[0] for x in rows)/1e9;last=max(x[-1] for x in rows)/1e9
  print('bounds relative to first ms',*[round((x-first)*1000,1) for x in (lo,hi,last)])
  for u,v in zip(b,b[1:]):
   if v[5]-u[5]>.0251:
    print('long',n,round(1000*(v[5]-u[5]),2),'from first',*[round((x-first)*1000,2) for x in v[:-1]],'previous',*[round((x-first)*1000,2) for x in u[:-1]])
  import re
  st=[(int(i),int(t)/1e9) for i,t in re.findall(r'STAGE (\d+) (\d+)',Path(n+'-dual.log').read_text())]
  if st:
   print('stage ms relative to first',[(i,round(1000*(t-first),1)) for i,t in st if i not in (53,54,57,58)])
   print('initial commit offset/release duration',[(round((x[0]-first)*1e3,2),round((x[1]-x[0]*1e9)*1e-6,2)) for x in [(r[0]*1e-9,r[1]) for r in rows[::800]]])
   for l in Path(n+'-dual.log').read_text().splitlines():
    if l.startswith('TRACE '):
     t=list(map(int,l.split()[1:]))
     print(n,'go to worker,cb,desc,encoder,set,draw,end,commit,cb,encoder,encode,commit',round((t[0]*1e-9-st[-1][1])*1000,2),*[round((v-u)/1e6,2) for u,v in zip(t[1:],t[2:])])
