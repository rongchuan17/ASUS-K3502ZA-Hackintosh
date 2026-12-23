from pathlib import Path
import re,json,datetime
d=Path(__file__).resolve().parent
data=[json.loads(l) for l in (d/'counters.jsonl').read_text().splitlines() if l.endswith('}')]
r=[s for s in data if 'error' not in s['xe']]
b={k:int(v) for k,v in re.findall(r'"xe-([\w-]+)" = (\d+)',(d/'before.txt').read_text())}
out=dict(start=r[0]['at'],last=r[-1]['ms'],rows=len(r),errors=len(data)-len(r),before=b,delta={k:r[-1]['xe'][k]-v for k,v in b.items()},events={})
for k in ('rec-resets gpu-reset-diag-count wake-timeout-count stranded-null-timeouts stranded-work-count stranded-wakes rcs-idle-wait-timeouts ccs-switch-wait-timeouts ccs-timeout-seen-mask ccs-timeout-empty-mask ccs-timeout-repeated-mask ccs-resume-notifies ccs-duplicate-null ccs-synthetic-retire-blocked rec-sibrestores rec-sibreplays rec-pend-bankflip-skips').split():
 vals=[s for s in r if s['xe'].get(k)]
 out['events'][k]=[vals[0]['at'],vals[-1]['xe'][k]] if vals else 0 if all(k in s['xe'] for s in r) else None
out['lastCCSChange']=max([a['at'] for a,b in zip(r[1:],r) if a['xe']['perf-rb-submits-ccs']!=b['xe']['perf-rb-submits-ccs']]+[r[0]['at']])
out['endCCS']=r[-1]['xe']['perf-rb-submits-ccs']
out['snapshots']={k:[json.loads(f.read_text())['next'] for f in sorted(d.glob('*-'+k+'.json'))] for k in ['gpu-reset-v1','timeout-stranded-diag-v1','ui-timeout-v1']}
print(json.dumps(out,ensure_ascii=False,indent=2))
