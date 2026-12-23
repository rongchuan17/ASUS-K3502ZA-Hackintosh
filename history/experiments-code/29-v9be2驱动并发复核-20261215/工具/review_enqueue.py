from context import *
import collections
buckets=collections.defaultdict(list)
for name in ['enqueue','enqueue_pair','enqueue_full']:
 d=out/name
 for path in sorted(d.glob('[1-4][AC].csv')):
  version='v4.17' if path.stem.endswith('A') else 'v4.21'
  log=path.with_suffix('.log').read_text()
  check(re.findall(r'v9mtlinitfix (v[0-9.]+):[^ ]+ pid=\d+\] installed hooks',log)==[version],'version')
  r=rows(path)
  check(len(r)==24 and sum(x['tracked'] for x in r)==288 and all(not any(x[k] for k in ('err','active','pending','oom','split_tmo')) for x in r),'correctness')
  check(int(re.search('failures=([0-9]+)',log)[1])==sum(x['pace_tmo']>0 for x in r),'timeout agreement')
  for x in r:
   buckets[('paired' if name=='enqueue_full' else 'first',version,int(x['marker']))].append(x)
records=[]
for (group,ver,sig),r in sorted(buckets.items()):
 valid=[x for x in r if x['observed']==x['waits']==1 and x['enter']<=x['trigger']<min(x['handler_exit'],x['returned'])]
 lag=[x['returned']-x['trigger'] for x in valid]
 rec=dict(group=group,version=ver,enqueue=sig,observations=len(r),valid=len(valid),pace_timeouts=int(sum(x['pace_tmo'] for x in r)),early=sum(x['returned']<x['handler_exit'] for x in valid),median_ms=round(stats.median(lag),4),max_ms=round(max(lag),4))
 records.append(rec);print(*rec.values())
table(out/'enqueue-summary.csv',records)
