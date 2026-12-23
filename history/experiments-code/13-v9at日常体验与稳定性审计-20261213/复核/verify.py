from pathlib import Path
import subprocess as sp,sys,csv,json,hashlib,re
f=Path(__file__).resolve().parent;e=f.parent/'证据'
def read(n):return (e/n).read_text()
for src,n in [('presentation','frame-stats.csv'),('analyze_frames','frames.json'),('measure','metrics.json')]:
 assert sp.check_output([sys.executable,'-B',f/(src+'.py')])==(e/n).read_bytes()
assert read('identity-start.txt')==read('identity-end.txt') and 'MISMATCH' not in read('identity-start.txt')
for uuid in ['113C78E0-A317-3678-92A1-D605AA6233E3','B96A8448-9D17-3F78-B76D-15A0B359A9A0','BA3AA1C0-FE6B-33B3-9D85-73F848394E3D']:
 assert uuid in read('runtime.txt') and uuid in read('loaded-final.txt')
a=[json.loads(read(n+'.json')) for n in 'before after-present after-load after-ci after-preview end final'.split()]
for s in a:
 assert s['trace']['asus-ui-timeout-v1']['next']==s['gpu']['xe-bcs-synthetic-retire-blocked']==1
 assert s['trace']['asus-bcs-wake-source-v1']['frozen']==1
 assert not s['reports_since_boot'] and s['gpu']['xe-gpu-reset-diag-count']==s['gpu']['xe-rec-resets']==s['gpu']['xe-fwack-timeouts']==s['gpu']['xe-fw-underflow']==0
assert sorted([k for k in a[0]['gpu'] if len({x['gpu'][k] for x in a})>1])==['xe-async-ccs-defers','xe-fwack-pending','xe-fwack-reused','xe-rcs-single-el-blocks']
evt=json.loads(read('events-final.json'))
assert not evt['following'] and not evt['errors'] and evt['exit']==0 and any(t[1]=='GPURestartSkipped' for t in evt['control'])
b=json.loads(read('frames.json'));m=json.loads(read('metrics.json'))
assert len(b['runs'])==8 and len(list(csv.DictReader(read('frame-stats.csv').splitlines())))==30
for name in b['runs']:
 r=[x for x in csv.DictReader(l for l in read(name+'.csv').splitlines() if l[0]!='#') if x['status']=='4']
 assert len(r)==b['runs'][name]['submitted']
 for i,x in enumerate(r):
  if not float(x['shown']):
   assert i<6 or (name.startswith('timed-') and abs(i-538)<=1)
for group in b['0.5'].values():
 assert sum(group['cycles'].values())==group['gaps'] and group['zero']==0
assert m['totals']==dict(ticks=13943,submitted=9668,zero=25)
assert m['pacing']['pairs']==m['pacing']['submitted2']==569 and m['pacing']['completed2_but_shown_other']==362
assert all(b[p]['repeat'+n+'_twice']['exact_pct']>90 and b[p]['repeat'+n+'_direct']['exact_pct']<45 for n in '23' for p in ['0.5','0.8'])
assert m['ci_accuracy']['peak']==2 and m['ci_accuracy']['pixels']==8612102
assert m['preview0']['peak']==0 and m['preview2']['peak']==6
assert m['load1']['n']+m['load2']['n']==1473 and m['stats']['util_counts']=={'0':384} and m['desktop']['util_counts']=={'0':248}
assert m['desktop']['pid']==m['stats']['pid']==m['quiet']['pid']
print('PASS: recomputed 3 tables, 8 presentation runs, 32 image comparisons, 2 compute loads, 7 state snapshots, runtime identifiers and event control')
