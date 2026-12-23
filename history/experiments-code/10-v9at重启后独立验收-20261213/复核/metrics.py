from pathlib import Path
import json,statistics as st,math
o=Path(__file__).resolve().parents[1]
e=o/'证据'
def read(p):return json.loads(p.read_text())
keys=read(o.parent/'09-v9as重启后独立验收-20261213/证据/metrics.json')['keys']+['xe-fwack-req-timeouts','xe-fwack-unconfirmed-targets','xe-rec-pend-readfail-skips']
import re
doc=o.parent/'07-增量诊断/20261213-v9at-独立验收深化修复候选/official-regressions-v410-v23.txt'
orig=re.findall(r'^  (xe-[a-z0-9-]+):',doc.read_text(),re.M)
assert len(orig)==12
keys+=sorted(set(orig)-set(keys))
assert len(set(keys))==24
snap=sorted([read(i) for i in [e/'before.json', *e.glob('after-*.json')]],key=lambda v:v['time'])
assert len({i['boot'] for i in snap})==1
res=dict(keys=keys,snapshots=[],delta={k:snap[-1]['gpu'][k]-snap[0]['gpu'][k] for k in keys})
for t in snap:
 g=t['gpu']
 b,w=[t['rings'][k] for k in ('asus-bcs-recent-batch-v1','asus-bcs-recent-v1')]
 res['snapshots'].append(dict(time=t['time'],power=t['power'],nonzero={k:g[k] for k in keys if g[k]},req=g['xe-fwack-req-max-wait-us'],target=g['xe-fwack-max-wait-us'],hws=g['xe-csb-pointer-hws-skips'],el=t['xepm']['rcs_single_el'],blocks=t['xepm']['rcs_single_el_blocks'],reset=t['trace']['asus-gpu-reset-v1']['next'],ui=t['trace']['asus-ui-timeout-v1']['next'],reports=t['reports_since_boot'],batch=b['next'],events=w['next'],batch_ms=b['span_ms'],event_ms=w['span_ms'],drops=b['dropped'],truncated=b['truncated'],ring_ok=all(v['frozen']==v['unstable']==v['inconsistent']==0 and v['valid']==v['capacity'] for v in (b,w))))
for name in ['long','fixed','reverse','fixed2']:
 if not (e/(name+'.json')).exists():continue
 j=read(e/(name+'.json'))
 rs=j['rows']
 assert len(rs)==6 and not any(r['errors'] for r in rs)
 for i,r in enumerate(rs):
  if name in ('long','reverse'):
   f=[list(map(float,l.split(',')[2:])) for l in (e/f'{name}{i}.csv').read_text().splitlines() if l.startswith('F,')]
   elapsed=sorted(row[-1]-row[0] for row in f)
   assert len(elapsed)==r['fg_frames'] and sum(t>16.67 for t in elapsed)==r['over16ms']
   assert abs(elapsed[math.floor(.99*len(elapsed))]-r['p99_ms'])<.001
   assert r['heavy']==r['worker']+(r['total_submits']-len(elapsed))/3 and r['sum']==r['worker']+r['total_submits']
   r['mix_rate']=r['sum']/r['duration']
   r['heavy_rate']=r['heavy']/r['duration']
  else:assert r['bg_draws']==7350
 med={i:{k:round(st.median(r[k] for r in rs if r['pace']==i),4) for k in rs[0]} for i in [0,1]}
 def diff(u,v):return {k:round(100*(v[k]/u[k]-1),3) for k in u if u[k] and k!='pace'}
 res[name]=dict(med=med,change=diff(med[0],med[1]),pairs=[diff(*sorted(rs[i:i+2],key=lambda r:r['pace'])) for i in [0,2,4]])
 if name in ('long','reverse'):
  res[name].update(timeouts=sum(r['mq_timeouts'] for r in rs),waits=sum(r['mq_waits'] for r in rs))
for group in [('long','reverse'),('fixed','fixed2')]:
 if not all(n in res for n in group): continue
 rr=sum([read(e/(n+'.json'))['rows'] for n in group],[])
 med={i:{k:round(st.median(r[k] for r in rr if r['pace']==i),5) for k in rr[0]} for i in [0,1]}
 res['all_'+group[0]]=dict(med=med,change=diff(med[0],med[1]))
print(json.dumps(res,indent=2))
