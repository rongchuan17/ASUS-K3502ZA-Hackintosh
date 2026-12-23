from pathlib import Path
import json
for folder,names in [(132,'abc'),(136,'def'),(136,['mix0','mix1'])]:
 p=next(Path('..').glob(str(folder)+'-*'))
 for n in names:
  a,b=[json.load(open(p/(n+'-'+s+'.json'))) for s in ['before','after']]
  print(folder,n,round((b['choices']['now']-a['choices']['now'])/1e6,1),*[b['counters'][k]-a['counters'][k] for k in ['ctx1-slot-calls','ctx1-slot-flush-ns','slot1-notram','perf-rb-submits-rcs']])
