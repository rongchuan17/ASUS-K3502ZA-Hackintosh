import json,sys
from pathlib import Path
for n in sys.argv[1:]:
 b,a=[json.load(open(n+'-'+v+'.json')) for v in ['before','after']]
 assert a['session']==b['session']==json.load(open('boot.json'))['session']
 assert all(not d['issues'] and not d['observations'] and not d['rare']['faultCount'] for d in [a,b])
 assert all(b['counters'][k]==v for k,v in a['counters'].items() if k.startswith(('csb-','bcs5-')) or 'wait-timeout' in k)
 print(n,a['time'],a['gt1']['changed'],a['q6']['excluded'],len(Path(n+'.txt').read_text().splitlines()))
