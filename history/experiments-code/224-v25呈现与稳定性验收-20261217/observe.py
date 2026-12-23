"""One-shot v25 snapshot and deltas. No sleep request, automatic scheduling or rendering."""
from pathlib import Path
import datetime,json,health,energy,sys
fields=('perf-rb-submits-rcs','perf-rb-submits-ccs','perf-rb-submits-bcs','rcs-q-multi-record','rcs-q-no-progress','bcs5-count','bcs5-expired','ctx1-init-invalid','ctx1-slot-invalid','wake-epoch','wake-5000-count','wake-5001-count','wake-timeout-count','gpu-reset-diag-count','rec-resets')
def delta(a,b):
 if not a or a['boot']!=b['boot']:return None
 x,y=a['counters'],b['counters']
 if any(k not in x or k not in y or y[k]<x[k] for k in fields):return None
 return {k:y[k]-x[k] for k in fields}
def run():
 directory=Path(__file__).absolute().parent/'daily'
 directory.mkdir(exist_ok=True)
 old=sorted(directory.glob('*.json'))
 before=json.loads((old[-1] if old else directory.parent/'initial.json').read_text())
 current=health.measure()
 current['delta']=delta(before,current)
 current['previous']=before['time']
 temps=[]
 for i in range(5):
  temps.append(energy.getenergy()[2])
  if i!=4:energy.time.sleep(.25)
 current['temperatureC']=temps
 path=directory/(datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S-%fZ')+'.json')
 with path.open('x') as f:json.dump(current,f,sort_keys=True,indent=2)
 print(path.name,current['time'],current['issues'],current['notes'],temps,current['delta'])
 return 2 if current['issues'] else 1 if current['notes'] else 0
if __name__=='__main__':sys.exit(run())
