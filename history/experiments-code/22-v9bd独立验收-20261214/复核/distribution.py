from pathlib import Path
import json,csv,statistics,math
o=Path(__file__).resolve().parents[1];e=o/'证据';r=next((o.parent/'07-增量诊断').glob('20261214-v9bd-重启*'))
out=[]
for g,p in [('archive',r/'evidence/cadence-csv'),('native',e/'native/cadence-csv'),('supplement',e/'supplement')]:
 for f in sorted(p.glob('*.csv')):
  if f.name.endswith('.worker.csv'):continue
  with f.open() as h:t=[float(x['presented_t']) for x in csv.DictReader(h) if float(x['presented_t'])>0]
  dt=[(b-a)*1000 for a,b in zip(t,t[1:])]
  short=sum(x<1000/60-2.2 for x in dt)
  long=sum(x>1000/60+2.2 for x in dt)
  n1=sum(abs(x-1000/120)<=2.2 for x in dt);n3=sum(abs(x-25)<=2.2 for x in dt)
  row=dict(group=g,tag=f.stem,intervals=len(dt),short=short,long=long,near8ms=n1,near25ms=n3,gt33=sum(x>33 for x in dt),other_miss=short+long-n1-n3,not_in_valid=1799-len(dt),max_ms=round(max(dt),3))
  out.append(row)
for g in ('archive','native','supplement'):
 q=[r for r in out if r['group']==g and 'heavy' in r['tag']]
 print(g,{k:sum(r[k] for r in q) for k in ('intervals','short','long','near8ms','near25ms','gt33','other_miss','not_in_valid')})
with (e/'distribution.csv').open('w') as h:
 w=csv.DictWriter(h,fieldnames=out[0]);w.writeheader();w.writerows(out)
