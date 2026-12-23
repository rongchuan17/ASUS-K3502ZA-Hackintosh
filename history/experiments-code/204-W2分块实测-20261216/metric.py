from activity import *
from latency import measure
from check_tiles import analyze,detail
def audit(p):
 analyze(p);detail(p)
 a,b=[json.load(open(p+'-'+k+'.json')) for k in ('before','after')]
 for k in ['perf-rb-submits-ccs','async-ccs-defers','ccs-idlw','ccs-switch-wait-timeouts','rcs-idle-wait-timeouts','bcs-idle-wait-timeouts']:
  print(k,b['counters'][k]-a['counters'][k])
 ev=events(p+'.bin')
 sel=measure(p+'.bin',p+'-after.json')
 windows=[list(map(int,l.split())) for l in open(p+'.txt')]
 def inside(x,y):
  return [i for i,m,enc,start,ret,rend,end,*_ in windows if start/1000<=x<y<=end/1000]
 ids=[k for k,v in sel.items() if len({i for *_,s,t in v for i in inside(s,t)})==19]
 print('covering all batches RCS',ids)
 c=collections.Counter(z for x,y,z in jobs(ev[1]) if inside(x,y))
 print('CCS contexts',c)
 if len(c)!=1 or len(ids)!=1:return
 out=collections.defaultdict(list)
 for i,m,enc,start,ret,rend,end,*_ in windows[1:]:
  r=[(x,y) for x,y,z in jobs(ev[0]) if z==ids[0][0] and i in inside(x,y)]
  cc=[(x,y) for x,y,z in jobs(ev[1]) if i in inside(x,y)]
  if len(r)!=1 or not cc:
   print('incomplete',i);continue
  x,y=r[0]
  high=[(round(v),round(w)) for k,rows in sel.items() if k[1]==0 for v,w,_,_,s,t in rows if s<end/1000 and t>start/1000]
  sample=[len(cc),cc[-1][1]-cc[0][0],x-start/1000,y-x,cc[-1][1]-y,rend/1000-y,len(high)]
  print('batch',i,m,*map(round,sample),high)
  out[m].append(sample)
 for m,r in sorted(out.items()):
  print('mode',m,len(r),'median records,ccs span,rcs entry,rcs span,ccs minus rcs end,host lag,high',*[round(median(v)) for v in zip(*r)],'RCS first by >100us',sum(v[4]>100 for v in r))
for p in sys.argv[1:]:audit(p)
