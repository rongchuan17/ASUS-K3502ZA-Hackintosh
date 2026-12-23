from pathlib import Path
import math,struct,json,re,collections
def q(a,f=.95):return round(sorted(a)[math.ceil(len(a)*f)-1],3) if a else None
def stats(a):return [len(a),*[q(a,f) for f in (.5,.95,.99,1)],sum(x>12.5 for x in a),sum(x>25.1 for x in a)]
def delta(t):return [(v-u)*1000 for u,v in zip(t,t[1:])]
def ms(r,i,j):return [(x[j]-x[i])*1000 for x in r]
D=collections.defaultdict(list)
for p in sorted(Path('.').glob('[0-9][cmCM].txt')):
 if not p.stat().st_size:print("excluded",p);continue
 if not Path(p.stem+'-after.json').exists() or not Path(p.stem+'-after.json').stat().st_size: continue
 n=p.stem;m=n[-1];a,b=[json.loads(Path(n+'-'+k+'.json').read_text()) for k in ('before','after')]
 assert all(not t['issues'] and not t['observations'] and t['counters']['bcs5-count']==0 for t in (a,b))
 raw=[list(map(float,l.split())) for l in p.read_text().splitlines()]
 assert all(x[6]==4 for x in raw)
 ticks=[float(l.split()[1]) for l in p.with_suffix('.err').read_text().splitlines() if l.startswith('T ')]
 start,end=raw[0][0]+.7,raw[-1][0]-.2
 if m.isupper():
  z=Path(n+'-dual.bin').read_bytes()
  assert struct.unpack_from('<5I',z)==(0x31444352,1,72,8,800)
  rows=list(struct.iter_unpack('<9Q',z[20:]))
  assert len(rows)==6400 and all(0<a<=b<=c<=d<=done and a<=gs<=ge<=cs<=ce<=done and c<=cs for a,b,c,d,gs,ge,cs,ce,done in rows)
  log=Path(n+'-dual.log').read_text()
  assert 'errors=0 wrong=0' in log and 'tmo=0 active=0 pending=0' in log
  start=min(x[0] for x in rows)/1e9;end=max(x[8] for x in rows)/1e9
  assert raw[0][0]<start<end<max(x[5] for x in raw)
 for label,lo,hi in [('all',start-.05,end+.05),('hot',start+.15,end),('cold',start-.05,start+.15)]:
  y=[x for x in raw if lo<=x[5]<=hi]
  assert len(y)>2 and all(u[5]<v[5] for u,v in zip(y,y[1:]))
  g=delta([x[5] for x in y]);cv=delta([x for x in ticks if lo<=x<=hi])
  pairs=[(u,v) for u,v in zip(y,y[1:]) if v[5]-u[5]>.0125]
  ready=[(u[5]-v[4])*1e3 for u,v in pairs]
  if label=='all':
   print(n,'s',round(end-start,3),'present',stats(g),'tick',stats(cv),'missing',sum(lo<=x[2]<=hi and x[5]<=0 for x in raw),'alreadyDone',sum(x>=0 for x in ready))
   print('p95 dispatch drawable encode commit gpuWait gpuRun gpuToPresent callback',*[q(ms(y,i,j)) for i,j in [(0,1),(1,7),(7,2),(2,8),(2,3),(3,4),(4,5),(5,11)]])
   for u,v in pairs:
    if v[5]-u[5]>.0251:print('long',n,'at',round((v[5]-start)*1e3,2),'gap',round((v[5]-u[5])*1e3,2),'readyBeforePrev',round((u[5]-v[4])*1e3,2),'ticks',sum(u[5]<x<=v[5] for x in ticks))
  D[m,label].append((g,ready,cv,ms(y,4,5),ms(y,2,3),ms(y,9,5) if m.upper()=='M' else []))
for (m,label),v in sorted(D.items()):
 g,ready,cv,lag,wait,late=[sum(x,[]) for x in zip(*v)]
 print(m,label,stats(g),'ready',sum(x>=0 for x in ready),'tickmax',q(cv,1),'lag50/95',q(lag,.5),q(lag),'wait95',q(wait),'late',sum(x>4 for x in late))
