"""Audit all observations including failures. A timeout always fails the round."""
from context import *
import collections
def audit(folder):
 d=out/folder
 with (d/'results.csv').open() as fp:trials=list(csv.DictReader(fp))
 check(len(trials)==12,'round count')
 groups=collections.defaultdict(list);slow=[];verdict=[]
 for row in trials:
  tag=row['tag'];x=load(d/(tag+'.json'))
  check(all(str(x[k])==v for k,v in row.items()),'results')
  cmds=rows(d/(tag+'.csv'))
  n=int(x['bg_queues']);depth=int(x['depth'])
  check(x['bg_draws']==len(cmds)==2880 and x['handoffs']==x['cb_checked']==x['cb_expected']==x['fg_frames']+2880,'count')
  check(x['cb_exact']==x['boot_matched']==x['counters_valid']==x['kernel_clean']==1,'status')
  check(all(x[k]==0 for k in ('errors','oom','reset_delta','rec801_delta','wake_to_delta','diag_delta')),'health')
  check(boot in (d/(tag+'.log')).read_text(),'boot')
  check(pct([y['returned']-y['start'] for y in cmds],.99)==x['commit99'],'P99')
  for cmd in cmds:
   t=cmd['start'];span=cmd['returned']-t
   if span<25:continue
   prior=[y for y in cmds if y['queue']==cmd['queue'] and y['returned']<=t<y['completed']]
   slow.append(dict(tag=tag,queue=int(cmd['queue']),idx=int(cmd['idx']),commit=round(span,3),prior=len(prior),earliest_prior_callback=round(min((y['completed']-t for y in prior),default=0),3)))
  ok=not (x['timeouts'] or x['split_tmo'])
  verdict.append(dict(tag=tag,pace_timeouts=int(x['timeouts']),split_timeouts=int(x['split_tmo']),timeout_check='PASS' if ok else 'FAIL'))
  groups[(n,depth,x['arm'])].append(x)
 summary=[]
 for (n,depth,arm),group in groups.items():
  s=dict(queues=n,depth=depth,arm=arm,rounds=len(group),timeouts=int(sum(y['timeouts'] for y in group)),split_timeouts=int(sum(y['split_tmo'] for y in group)),cb=int(sum(y['cb_checked'] for y in group)))
  for k in ['mean_out','commit99','bg_s','fg_s','p99_ms','waits','pkg']:
   s[k]=round(stats.mean(y[k] for y in group),4)
  print(*s.values())
  summary.append(s)
 table(d/'verdict.csv',verdict)
 table(d/'descriptive.csv',summary)
 if slow:table(d/'long-commits.csv',slow)
 check(not sum(x['pace_timeouts']+x['split_timeouts'] for x in verdict),'timeout gate FAIL (retained)')
if __name__=='__main__':audit(sys.argv[1])
