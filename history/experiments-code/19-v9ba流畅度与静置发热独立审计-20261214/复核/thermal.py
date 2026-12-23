from pathlib import Path
import json,statistics as st,collections
o=Path(__file__).resolve().parents[1];e=o/'证据'
a=[json.loads(t) for t in (e/'live.jsonl').read_text().splitlines()]
def describe(l):
 return (min(l),st.median(l),max(l))
def report(l):
 if len(l)<2:return
 b,h=l[0],l[-1];dt=h['t']-b['t'];c=[j-i for i,j in zip(b['cpu'],h['cpu'])]
 print(b['time'][11:19],h['time'][11:19],len(l),'seconds',round(dt,2),'cpu_busy_pct',round(100*(1-c[2]/sum(c)),2),'input_idle_min',round(min(q['idle'] for q in l),1))
 print({k:describe([x['temps'][k] for x in l]) for k in b['temps']},'rpm',describe([x['rpm'] for x in l]),'util',describe([x['util'] for x in l]))
 print('masks',collections.Counter(x['xe']['xe-fw-grace-held-dom'] for x in l))
 print({k.replace('xe-perf-rb-submits-',''):h['xe'][k]-v for k,v in b['xe'].items() if k.startswith(('xe-fw-hold-','xe-perf-rb-submits','xe-fw-grace-hits','xe-fw-grace-miss','xe-fw-grace-release'))})
 print('nonzero', {k:max(q['xe'][k] for q in l) for k in b['xe'] if k.startswith(('xe-rec-801','xe-fw-underflow','xe-fw-leakdrops','xe-fw-stale','xe-wake-epoch','xe-fwack-timeouts','xe-rec-resets','xe-wake-timeout','xe-gpu-reset-diag')) and any(q['xe'][k]!=0 for q in l)})
report(a)
block=[]
for x in a:
 if x['idle']<30 or block and x['idle']<block[-1]['idle']:
  if len(block)>=5:report(block)
  block=[]
 if x['idle']>=30:block.append(x)
if len(block)>=5:report(block)
p=[json.loads(t) for t in next(o.parent.glob('18-*/证据/observe.jsonl')).read_text().splitlines()]
print('az',p[0]['time'],p[-1]['time'],collections.Counter(x['xe']['xe-fw-grace-held-dom'] for x in p),p[-1]['xe']['xe-perf-rb-submits-total']-p[0]['xe']['xe-perf-rb-submits-total'])
