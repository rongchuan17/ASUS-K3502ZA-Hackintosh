import json,sys,ast
from pathlib import Path
base=json.load(open('boot.json'))
for n in sys.argv[1:]:
 d=json.load(open(n+'-after.json'))
 assert d['session']==base['session'] and not d['issues'] and not d['observations'] and not d['rare']['faultCount']
 assert all(d['counters'][k]==v for k,v in base['counters'].items() if k.startswith(('csb-','bcs5-')) or 'wait-timeout' in k)
 print(n,d['time'],d['gt1']['changed'],len(d['q6']['rows']),d['q6']['excluded'])
for f in ['a0','b0','p0','r1','c1']:
 print(f,[max(ast.literal_eval(l[8:])) for l in Path(f+'.log').read_text().splitlines() if l.startswith('samples ')])
