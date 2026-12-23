import sys,json,math,statistics
from pathlib import Path
from collections import namedtuple,Counter
import health
Row=namedtuple('Row','idx offset tick start acquired commit returned gs ge complete shown notified state')
def stats(seq):
 v=sorted(seq)
 if not v:return {}
 def p(k):return v[math.ceil(k*len(v))-1]
 return dict(n=len(v),median=round(statistics.median(v),4),p95=round(p(.95),4),p99=round(p(.99),4),maximum=round(v[-1],4))
def measure(rows,hz):
 if len(rows)<2:raise ValueError('sample')
 if any(r.shown<=0 or r.state!=4 or not r.tick<=r.start<=r.acquired<=r.commit<=r.returned or r.gs<=0 or r.ge<r.gs or r.complete<r.commit for r in rows):raise ValueError('frame metadata')
 if any(a.idx+1!=b.idx or a.shown>=b.shown for a,b in zip(rows,rows[1:])):raise ValueError('non-monotonic presentation')
 period=1000/hz
 threshold=12.0 if abs(hz-120)<1 else (20.0 if abs(hz-60)<1 else period*1.5)
 dt=[(r.shown-l.shown)*1000 for l,r in zip(rows,rows[1:])]
 delta=lambda a,b:stats([(getattr(r,a)-getattr(r,b))*1000 for r in rows])
 long=[dict(frame=int(r.idx),ms=round(t,4),tickGap=round((r.tick-l.tick)*1000,4),acquire=round((r.acquired-r.start)*1000,4),completeBeforePrevious=round((l.shown-r.complete)*1000,4)) for l,r,t in zip(rows,rows[1:],dt) if t>threshold]
 return dict(interval=stats(dt),fps=round(1000*len(dt)/sum(dt),3),threshold=threshold,longCount=len(long),longPct=round(100*len(long)/len(dt),3),over1_5=sum(t>period*1.5 for t in dt),over25=sum(t>25 for t in dt),over33=sum(t>33 for t in dt),gpu=delta('ge','gs'),acquire=delta('acquired','start'),tickToStart=delta('start','tick'),commitToComplete=delta('complete','commit'),completionToShow=delta('shown','complete'),tickToShow=delta('shown','tick'),long=long)
def power(p,first,last):
 z=[list(map(int,l.split()[1:])) for l in (p/'power').read_text().splitlines() if l.startswith('active ')]
 z=[r for r in z if first<=r[0]/1e9<=last]
 if len(z)<2 or len(set(r[3] for r in z))!=1:raise ValueError('power coverage')
 total=(z[-1][0]-z[0][0])/1e9
 if total<(last-first)*.85 or any(not 0<b[0]-a[0]<300000000 for a,b in zip(z,z[1:])):raise ValueError('power gap')
 watts=[round(sum((b[i]-a[i])%2**32 for a,b in zip(z,z[1:]))/(2**z[0][3])/total,2) for i in (4,5,6)]
 return dict(temp=stats([r[2] for r in z]),seconds=round(total,3),package_ia_gt_W=watts,floorSamples=Counter(r[7] for r in z))
def analyze(p):
 mode=(p/'ok').read_text().strip()
 meta={v[0]:v[1:] for v in (l.split() for l in (p/'meta').read_text().splitlines()) if v and v[0] in ('begin','profile','end','result')}
 if meta['begin']!=meta['end'] or mode!=meta['profile'][0]:raise ValueError('display changed')
 hz=float(meta['profile'][1]);nominal=float(meta['begin'][-1])
 if nominal and abs(nominal-hz)>1:raise ValueError('refresh')
 frames=[Row(*map(float,l.split())) for l in (p/'frames').read_text().splitlines()]
 n,ticks,skipped,done,seen,fail,visible=map(int,meta['result'])
 if n!=int(meta['profile'][-1]) or n!=done or n!=seen or n!=len(frames) or fail or not visible:raise ValueError('incomplete')
 if not all(r.idx==i and r.state==4 and all(math.isfinite(x) for x in r) for i,r in enumerate(frames)):raise ValueError('invalid output')
 if (mode=='scroll')!=(max(r.offset for r in frames)>0):raise ValueError('content')
 x,y=[json.loads((p/(s+'.json')).read_text()) for s in ('before','after')]
 if any(health.inspect(d)!=([],[]) for d in (x,y)) or x['boot']!=y['boot']:raise ValueError('health')
 warm=round(hz*.5)
 rows=frames[warm:]
 r=measure(rows,hz)
 r.update(tag=p.name,mode=mode,screen=meta['begin'],panel=meta['profile'][2:4],hz=hz,ticks=ticks,coalesced=skipped,warmup=warm,zeroFrames=[int(v.idx) for v in frames if v.shown<=0],power=power(p,rows[0].shown,rows[-1].shown),submits={k:y['counters']['perf-rb-submits-'+k]-x['counters']['perf-rb-submits-'+k] for k in ['rcs','ccs','bcs']})
 return r
if __name__=='__main__':
 data=[analyze(Path(p)) for p in sys.argv[1:]]
 if not data or any((r['screen'],r['hz'],r['panel'])!=(data[0]['screen'],data[0]['hz'],data[0]['panel']) for r in data):raise ValueError('modes differ')
 print(json.dumps(data,indent=2))
