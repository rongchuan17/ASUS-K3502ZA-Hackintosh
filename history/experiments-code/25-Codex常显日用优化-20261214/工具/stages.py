"""Correlate actual vs requested timing and simultaneous pressure, without changing probe."""
from audit import *
def segments(d,tag):
 r=load(d/(tag+'.json'))
 f=rows(d/(tag+'.csv'))
 shown=[z for z in f if z['presented_t']>0]
 meter=read(d/(tag+'.jsonl'))
 out=[]
 for i in range(0,len(meter)-1):
  a,b=meter[i:i+2]
  frames=[(x,y) for x,y in zip(shown,shown[1:]) if a['wall']<=y['commit_wall_s']<b['wall']]
  if len(frames)<20:continue
  m=report([a,b])
  dt=[(y['presented_t']-x['presented_t'])*1e3 for x,y in frames]
  req=[(y['final_present_at_t']-x['final_present_at_t'])*1e3 for x,y in frames]
  time_to_target=[(y['final_present_at_t']-y['host_t'])*1e3 for x,y in frames]
  delta=[(y['presented_t']-max(y['gpu_end_t'],y['final_present_at_t']))*1e3 for x,y in frames]
  pre=[y['pre_gpu_ms'] for x,y in frames]
  out.append(dict(folder=d.name,tag=tag,sec=i,rcs=m['rcs'],bcs=m['bcs'],cpu=m['ia'],gt=m['gt'],pkg=m['pkg'],temp=b['temp'],codex=m['codex'],ws=m['ws'],n=len(frames),hit=sum(abs(v-1000/60)<=2.2 for v in dt),reqhit=sum(abs(v-1000/60)<=2.2 for v in req),reqdelay=pct(time_to_target,.5),pre=pct(pre,.95),residual=pct(delta,.95),elapsed=round(b['t']-a['t'],3)))
 return out
records=[]
for folder in sorted(e.glob('*/series.json')):
 for r in load(folder):
  d=folder.parent;series=segments(d,r['tag'])
  records.extend(series)
  print(d.name,r['tag'],len(series),'hits',sum(x['hit'] for x in series),'scheduled',sum(x['reqhit'] for x in series),'of',sum(x['n'] for x in series),'RCS',min(x['rcs'] for x in series),max(x['rcs'] for x in series),'goal ms',min(x['reqdelay'] for x in series),max(x['reqdelay'] for x in series))
if records:
 with (e/'seconds.csv').open('w') as fp:
  w=csv.DictWriter(fp,fieldnames=records[0]);w.writeheader();w.writerows(records)
