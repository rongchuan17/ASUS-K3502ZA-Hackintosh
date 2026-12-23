import json,re,datetime,statistics
from pathlib import Path
d=Path(__file__).resolve().parent
folders=[d,d.parent/'20261217-223904-049911',d.parent/'20261217-224046-982982']
data=sorted([json.loads(line) for p in folders for line in (p/'counters.jsonl').read_text().splitlines() if line.endswith('}')], key=lambda s:s['at'])
rows=[s for s in data if 'error' not in s['xe']]
keys='rec-resets wake-timeout-count stranded-null-timeouts stranded-work-count ccs-resume-notifies ccs-duplicate-null ccs-timeout-repeated-mask ccs-synthetic-retire-blocked rec-sibrestores rec-sibreplays rec-pend-bankflip-skips gpu-reset-diag-count'.split()
x=[i['xe'] for i in rows]
summary={'samples':len(rows),'errors':[i for i in data if 'error' in i['xe']],'first':rows[0]['at'],'end':rows[-1]['ms'],'peak':{k:max(r[k] for r in x) for k in keys}}
summary['endCCS']=x[-1]['perf-rb-submits-ccs']
summary['lastChange']=max(a['at'] for a,b in zip(rows[1:],rows) if a['xe']['perf-rb-submits-ccs']!=b['xe']['perf-rb-submits-ccs'])
summary['snapshots']={tag:[json.loads(f.read_text())['next'] for p in folders for f in sorted(p.glob('*-'+tag+'.json'))] for tag in ('gpu-reset-v1','ui-timeout-v1','timeout-stranded-diag-v1')}
log=d/'complete.log'
if log.exists():
 lines=log.read_text().splitlines()
 post=[l for l in lines if l[:23]>'2026-12-17 22:38:25.168' and l.startswith('2026')]
 summary['logs']={k:sum(k in l for l in lines) for k in ['GPURestartSkipped','GPURestartBegin','GPURestartEnd','no channel associated','synchronize timed out','Signaling hardware error','initial wait for 1 second expired']}
 waits=[(l[:23],int(m[1]),int(m[2])) for l in post if (m:=re.search(r'initial wait for 1 second expired.*stamp (\d+) \(gpu_stamp=(\d+)\)',l))]
 summary['waits_after']={'count':len(waits),'first':waits[:1],'last':waits[-1:],'unique':len(set(w[1] for w in waits)),'all_gap_1':all(a-b==1 for _,a,b in waits)}
 summary['sync_after']=sum('synchronize timed out' in l for l in post)
print(json.dumps(summary,indent=2))
