from pathlib import Path
from statistics import median
import json,sys,collections
import audit
out=Path(sys.argv[1])
lines=Path(str(out)+'.log').read_text().splitlines()
starts={};temps=[];power=collections.defaultdict(list);hot=[];i=-2;waiting=[]
for line in lines:
 v=line.split()
 if not v:continue
 if v[0]=='batch':i=int(v[1]);waiting=[]
 if v[0]=='cool':waiting.append(int(v[2]));hot.append(int(v[2]))
 if v[0] in ['start','running','startup','post']:
  if v[0]=='start':
   assert len(waiting)>=21 and max(waiting[-21:])<=75 and sum(waiting[-21:])<=68*21 and max(waiting[-5:])<=65
   assert int(v[2])<=68
   starts[i]=(int(v[2]),int(v[3]))
  temps.append(int(v[2]))
  if v[0]=='running':power[i].append(int(v[3]))
d=audit.check(out/'after.json');b=audit.check(out/'before.json')
print('passive cooling peak',max(hot),'during active preflight, start, sample, post',max(temps))
assert max(temps)<90 and 'success' in lines and len(starts)==13
assert len(list(out.glob('b*[ab].csb')))==26
g=collections.defaultdict(dict)
for line in open(out/'times'):
 i,n,enc,launch,ret,rend,end,w,cs,ce,rs,re=map(int,line.split())
 print('batch',i,'n',n,'temp,requested',starts[i],'running floor requests',power[i])
 if i<0:continue
 g[i//2][n]=[starts[i][1],(rend-enc)/1000,(end-enc)/1000,(rend-launch)/1000,(end-launch)/1000]
assert len(g)==6 and all(set(p)=={1,4} for p in g.values())
print('floor confound',collections.Counter((p[1][0],p[4][0]) for p in g.values()))
for k in (True,False):
 a=[p for p in g.values() if (p[1][0]==p[4][0])==k]
 if a:print('same requested',k,len(a),[round(median(p[4][j]-p[1][j] for p in a)) for j in range(1,5)])
print('CCS submits',d['counters']['perf-rb-submits-ccs']-b['counters']['perf-rb-submits-ccs'])
