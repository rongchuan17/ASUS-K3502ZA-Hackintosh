import json,struct,re
from pathlib import Path
from collections import Counter
tot={'C':Counter(),'c':Counter()}
for f in sorted(Path('.').glob('?*-after.json')):
 if not f.stat().st_size:continue
 n=f.name.split('-')[0]
 a,b=[json.loads(Path(n+'-'+s+'.json').read_text()) for s in ('before','after')]
 assert a['session']==b['session']==json.loads(Path('boot.json').read_text())['session']
 for j in (a,b):
  assert not j['issues'] and not j['observations']
  assert all(j['counters'][k]==0 for k in 'rcs-q-no-progress ctx1-slot-invalid ctx1-init-invalid'.split())
 d={k:b['counters'][k]-v for k,v in a['counters'].items()}
 tot[n[-1]].update(d)
 print(n,'busy multi selected scans queued vacant skipped empty',*[d['q1-'+k] for k in 'busyentry multiafter selected peerscan peerqueued peervacant peerskipped'.split()],d['rcs-q-empty-probes'])
 print('drift',d['rcs-single-el-blocks']-d['q1-busyentry']-d['q1-multiafter'],d['q1-peerscan']-d['q1-peerqueued']-d['q1-peervacant'])
 if n.endswith('C'):
  p=Path(n+'-dual.bin')
  x=list(struct.iter_unpack('<13Q',p.read_bytes()[20:]))
  l=p.with_suffix('.log').read_text()
  assert len(x)==1600 and 'errors=0 wrong=0' in l and 'TIMING invalid=0 compute_start_before_render_end=0' in l
  start=lambda i:int(re.search('STAGE '+str(i)+' (.+)',l)[1])/1e9
  end=max(z[8] for z in x)/1e9
  y=[list(map(float,t.split())) for t in Path(n+'.txt').read_text().splitlines()]
  assert all(t[6]==4 for t in y)
  def gap(a,b):
   z=[r[5] for r in y if a<=r[5]<=b]
   return round(max(v-u for u,v in zip(z,z[1:]))*1000,3)
  print('rate,first,steady',round(1600/(end-start(401))),gap(start(201)-.05,start(201)+.2),gap(start(401),end))
 for eng in ['rcs','ccs','bcs']:
  print(eng,d['perf-rb-submits-'+eng],*[d['q1-'+eng+'-'+k] for k in 'le1 le3 le5 le50 over50 lost'.split()])
for group,d in tot.items():
 print(group,'totals',*[d['q1-'+k] for k in 'busyentry multiafter selected peerscan peerqueued peervacant peerskipped'.split()])
 for eng in ['rcs','ccs','bcs']:
  print(eng,d['perf-rb-submits-'+eng],*[d['q1-'+eng+'-'+k] for k in 'le1 le3 le5 le50 over50 lost'.split()])
