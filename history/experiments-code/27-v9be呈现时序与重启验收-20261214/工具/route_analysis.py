from lib import *
def analyze(d):
 log=(d/'probe.log').read_text()
 direct=d.name.endswith('D')
 check('route='+('direct' if direct else 'render')+' precleared=3' in log,'mode')
 q={k:float(v) for k,v in re.findall(r'(\w+)=([-0-9.]+)',next(l for l in log.splitlines() if l.startswith('ROUTE_DIAGNOSTIC')))}
 t=rows(d/'frames.csv.ticks');frames=rows(d/'frames.csv')
 s=[x for x in t if x['submitted']];a=[x for x in s if x['shown']>0]
 check(len(t)==q['ticks_120hz'] and len(s)==len(frames)==q['submitted'] and len(a)==q['shown'] and q['max_fps']==120 and q['cb_errs']==0,'frame count')
 check(all((x['status']==-1 and x['gpu0']==x['gpu1']==x['completed']==0) if direct else (x['status']==4 and x['completed']>0) for x in s),'route integrity')
 wk=rows(d/'worker.csv')
 check(all(x['status']==4 for x in wk) and wk[0]['submit_mach_s']<t[0]['tick'] and max(x['done_mach_s'] for x in wk)>t[-1]['tick'] and 'iters=2200 threads=65536' in (d/'worker.log').read_text(),'background')
 dt=[(y['shown']-x['shown'])*1000 for x,y in zip(a,a[1:])]
 valid=sum(y>0 for y in dt);hits=sum(abs(y-1000/60)<=2.2 for y in dt)
 check(hits==q['hit_2x'] and valid==q['valid_intervals'] and q['expected_60hz']==1200,'score')
 offset=stats.median(x['commit_wall_s']-x['commit_t'] for x in frames)
 lo,hi=t[0]['tick']+offset,t[-1]['tick']+offset
 m=readmeter.report([x for x in readmeter.read(d/'samples.jsonl') if lo<=x['wall']<=hi])
 check(m['seconds']>=17 and m['health'] and m['sched']['rcs_el1_seen']==0,'sample')
 focus=[l.split()[1] for l in (d/'focus.log').read_text().splitlines() if lo<=float(l.split()[0])<=hi]
 def metric(x,y,p=.99):return pct([1000*(r[x]-r[y]) for r in a],p)
 return dict(tag=d.name,draw=not direct,ticks=len(t),shown=len(a),submitted=len(s),hits=hits,he=round(hits/1199*100,2),hv=round(hits/valid*100,2),nonpos=len(dt)-valid,late=sum(r['shown']-r['tick']>.045 for r in a),lag50=metric('shown','tick',.5),lag99=metric('shown','tick'),lead50=metric('requested','tick',.5),lead99=metric('requested','tick'),drawable99=metric('drawable','start'),target_to_shown99=metric('shown','requested'),aftertarget=sum(r['commit']>r['requested'] for r in s),skips=sum(r['skip']==1 for r in t),chat=focus.count('chat'),other=focus.count('other'),w=sorted(set(v.get('width',0) for v in m['window'])),batches=len(wk),rcs=m['rcs'],ccs=m['ccs'],bcs=m['bcs'],pkg=m['pkg'],peak=m['temp'][2])
if __name__=='__main__':
 root=j/'routes';rs=[analyze(p.parent) for p in sorted(root.glob('*/frames.csv.ticks'))]
 table(root/'results.csv',rs);print((root/'results.csv').read_text())
