from readmeter import *
import csv
e=Path(__file__).resolve().parents[1]/'证据'
roll=[]
for label,stamp in [('initial','214516'),('opaque-wide','214732'),('opaque-narrow','215023')]:
 p=e/('desktop-'+stamp)
 samples=json.loads((p/'summary.json').read_text())
 z=samples['samples'];d=sum(t['end']['t']-t['start']['t'] for t in z)
 data=[r for i in range(3) for r in read(p/(str(i)+'.jsonl'))]
 durations=[t['sec'] for t in z]
 def mean(k):return round(sum(x[k]*d for d,x in zip(durations,z))/sum(durations),2)
 def client(k):return round(st.mean(x['qtime_per_s_1e6'][k] for x in z),3)
 watts={k:round(sum(((x['end'][k]-x['start'][k])&0xffffffff)/(2**x['end']['bits']) for x in z)/d,3) for k in ('pkg','ia','gt')}
 assert all(['120.00Hz' in samples[k]['power'] and not samples[k]['fan']['LeaseActive'] and samples[k]['fan']['CurrentMode']==0 for k in ['before','after']])
 roll.append(dict(label=label,source=p.name,seconds=round(d,2),**watts,tcxc=st.median(x['temps']['TCXC'] for x in data),rpm=st.median(x['rpm'] for x in data),rcs=mean('rcs'),bcs=mean('bcs'),held=mean('render'),busy=mean('busy'),idle_min=min(t['idle_min'] for t in z),windowserver=client('pid 216, WindowServer'),codex=client('pid 732, Codex (Aperitif)')))
with (e/'desktop.csv').open('w') as h:
 w=csv.DictWriter(h,fieldnames=roll[0]);w.writeheader();w.writerows(roll)
