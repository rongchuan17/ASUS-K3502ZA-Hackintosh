from pathlib import Path
import csv,math,statistics as st,json
f=Path(__file__).resolve().parent;e=f.parent/'证据';c,=(f.parents[1]/'07-增量诊断').glob('20261213-v9av-*/evidence')
def pct(x,p):return round(sorted(x)[math.ceil(len(x)*p)-1],3) if x else None
def calc(p):
 with p.open() as fp:ls=fp.read().splitlines()
 assert ls and not any('error' in l and 'bg_error=0' not in l for l in ls)
 rows=[{k:float(v) for k,v in rec.items()} for rec in csv.DictReader(l for l in ls if not l.startswith('#'))]
 def stats(a):
  valid=[r for r in a if r['requested'] and r['shown']>0 and r['completed']>0]
  intervals=[1000*(b['shown']-a['shown']) for a,b in zip(valid,valid[1:])]
  comp=[1000*(r['completed']-r['submit']) for r in valid]
  gpu=[1000*(r['gpu_end']-r['gpu_start']) for r in valid]
  pre=[1000*(r['gpu_start']-r['submit']) for r in valid if r['gpu_start']>0]
  lag=[1000*(r['shown']-r['tick']) for r in valid]
  hits=sum(abs(dt-1000/60)<=2.5 for dt in intervals)
  return dict(ticks=len(a),due=sum(r['seq']%2==0 for r in a),req=sum(int(r['requested']) for r in a),valid=len(valid),errs=sum(1 for r in a if r['requested'] and r['status']!=4),noShown=sum(1 for r in a if r['requested'] and not r['shown']),hit=round(100*hits/len(intervals),2),gap99=pct(intervals,.99),comp95=pct(comp,.95),gpu95=pct(gpu,.95),pre95=pct(pre,.95),lag50=pct(lag,.5),lag95=pct(lag,.95),over6=sum(v>6 for v in comp))
 start=rows[0]['tick']
 return dict(all=stats(rows),early=stats([r for r in rows if r['tick']<start+3]),late=stats([r for r in rows if r['tick']>=start+5]))
out={}
for p in sorted(c.glob('cadence-*.csv'))+sorted(e.glob('fresh*.csv')):
 if not p.stat().st_size:continue
 d=calc(p);out[p.stem]=d;v=d['all']
 print(p.stem,*[v[k] for k in ['due','req','valid','noShown','hit','gap99','comp95','gpu95','pre95','lag50']],d['early']['hit'],d['late']['hit'])
(e/'frames.json').write_text(json.dumps(out,indent=2))
