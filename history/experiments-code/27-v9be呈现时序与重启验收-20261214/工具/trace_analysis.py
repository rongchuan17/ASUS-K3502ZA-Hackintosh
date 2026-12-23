from lib import *
def analyze(d):
 log=(d/'probe.log').read_text()
 q={k:float(v) for k,v in re.findall(r'(\w+)=([-0-9.]+)',next(l for l in log.splitlines() if l.startswith('CADENCE_V7')))}
 a=rows(d/'frames.csv.ticks');b=rows(d/'frames.csv');sent=[x for x in a if x['submitted']];shown=[x for x in sent if x['shown']>0]
 period=1/120
 check(len(a)==q['ticks_120hz'] and len(b)==len(sent)==q['submitted'] and len(shown)==q['shown'],'count')
 check(q['mode']==12 and q['max_fps']==120 and q['expected_60hz']==1200 and q['cb_errs']==0,'mode and errors')
 check(all(x['status']==4 and x['seq']==y['tick_seq'] and abs(x['shown']-y['presented_t'])<.000001 and x['completed']>0 for x,y in zip(sent,b)),'row integrity')
 check(all(x['seq']==i for i,x in enumerate(a)),'sequence')
 def ms(x):return 1000*x
 def p99(t):return pct([ms(v) for v in t],.99)
 def diff(r,k):return [y[k]-x[k] for x,y in zip(r,r[1:])]
 tickdt=diff(a,'tick');targetdt=diff(a,'target');dt=diff(shown,'shown')
 check(min(tickdt)>0 and sum(t<=0 for t in dt)==q['non_pos_intervals'],'timing')
 hits=sum(abs(ms(t)-1000/60)<=2.2 for t in dt)
 check(hits==q['hit_2x'],'hit')
 late=[x for x in shown if x['shown']-x['tick']>.045]
 surface=[x for x in late if x['gpu1']<=x['requested']-period]
 ready=[x for x in surface if x['completed']<=x['requested']-period]
 skips=[x for x in a if x['skip']==1]
 tail=0;blocked=0
 for x in a:
  if x['submitted']:tail=x['completed']
  if x['skip']==1 and tail>=x['tick']:blocked+=1
 worker_n=0
 if (d/'worker.csv').exists():
  wk=rows(d/'worker.csv');wl=(d/'worker.log').read_text()
  check(wk[0]['submit_mach_s']<a[0]['tick'] and max(x['done_mach_s'] for x in wk)>a[-1]['tick'] and all(x['status']==4 for x in wk) and 'iters=2200 threads=65536' in wl and ('batches='+str(len(wk))+' errors=0') in wl,'worker')
  worker_n=len(wk)
 samples=readmeter.read(d/'samples.jsonl')
 # Use a direct commit-time conversion from the original paired wall and media values.
 offset=stats.median(x['commit_wall_s']-x['commit_t'] for x in b)
 low,high=a[0]['tick']+offset,a[-1]['tick']+offset
 used=[x for x in samples if low<=x['wall']<=high]
 m=readmeter.report(used)
 focus=[s.split()[1] for s in (d/'focus.log').read_text().splitlines() if low<=float(s.split()[0])<=high]
 check(len(focus)>=18 and len(used)>=18 and m['health'] and m['sched']['rcs_el1_seen']==0,'health/coverage')
 return dict(tag=d.name,depth=int(q['max_inflight']),ticks=len(a),nonpositive=int(q['non_pos_intervals']),tick99=p99(tickdt),tick_gap=sum(t>1.5*period for t in tickdt),target_gap=sum(t>1.5*period for t in targetdt),dispatch99=p99(x['start']-x['tick'] for x in sent),drawable99=p99(x['drawable']-x['start'] for x in sent),submit99=p99(x['commit']-x['drawable'] for x in sent),queue99=p99(x['gpu0']-x['commit'] for x in sent),completion99=p99(x['completed']-x['gpu1'] for x in sent),display99=p99(x['shown']-max(x['requested'],x['gpu1']) for x in shown),callback99=p99(x['callback']-x['shown'] for x in shown),skipped=len(skips),still_outstanding=blocked,no_drawable=sum(x['skip']==2 for x in a),submitted=len(sent),shown=len(shown),hits=hits,he=round(100*hits/1199,2),hv=round(100*hits/sum(t>0 for t in dt),2),lag50=q['host_lag_p50_ms'],lag99=q['host_lag_p99_ms'],late=len(late),early_gpu=len(surface),early_complete=len(ready),worker=worker_n,chat=focus.count('chat'),other=focus.count('other'),size=sorted(set((w.get('width'),w.get('height')) for w in m['window'])),rcs=m['rcs'],ccs=m['ccs'],pkg=m['pkg'],peak=m['temp'][2])
if __name__=='__main__':
 d=j/sys.argv[1];results=[]
 for folder in sorted(d.glob('*/frames.csv.ticks')):
  result=analyze(folder.parent);results.append(result)
  print(*(result[k] for k in ('tag','depth','he','lag99','queue99','display99','skipped','late','early_complete')))
 table(d/'trace.csv',results)
