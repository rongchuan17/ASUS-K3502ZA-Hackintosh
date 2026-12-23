from context import *
from verify423 import data
import collections
d=out/sys.argv[1]
groups=collections.defaultdict(list)
raw=data(d/'results.csv')
for x in raw:
 t=x['tag']
 s=load(d/(t+'.json'))
 arm=x['arm']
 check(all(str(s[k])==v for k,v in x.items()),'row')
 check(boot in (d/(t+'.log')).read_text(),'boot')
 ver='v4.23' if arm=='C' else 'v4.17'
 check(re.findall(r'v9mtlinitfix (v[0-9.]+):[^ ]+ pid=\d+\] installed hooks',(d/(t+'.log')).read_text())==[ver],'version')
 items=rows(d/(t+'.csv'))
 check(len(items)==s['bg_draws']==2880 and s['cb_checked']==s['handoffs']==s['cb_expected']==2880+s['fg_frames'],'checks')
 check(not any(s[k] for k in ('errors','oom','split_tmo','reset_delta','diag_delta','wake_to_delta','rec801_delta')),'errors')
 check(pct([y['returned']-y['start'] for y in items],.99)==s['commit99'],'commit')
 groups[(int(s['bg_queues']),int(s['depth']),arm)].append(s)
res=[]
for (n,b,arm),part in sorted(groups.items()):
 record=dict(n=n,b=b,arm=arm,rounds=len(part),checks=int(sum(x['cb_checked'] for x in part)),timeouts=int(sum(x['timeouts'] for x in part)))
 for k in ['commit99','callback99','p99_ms','fg_s','bg_s','pkg','ia','gt','mean_out']:
  record[k]=round(stats.mean(x[k] for x in part),3)
 print(*record.values())
 res.append(record)
table(d/'summary.csv',res)
print('total',sum(x['checks'] for x in res))
