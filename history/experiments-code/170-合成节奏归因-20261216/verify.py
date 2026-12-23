from pathlib import Path
import json,ast
ref=json.load(open('after.json'))
for n in 'c0 w0 w1 c1 d0 c2 c3 d1'.split():
 for suffix in ('before','ready','after'):
  d=json.load(open(n+'-'+suffix+'.json'))
  assert d['session']==ref['session'] and not d['issues'] and not d['rare']['faultCount']
  assert d['observations']==ref['observations']
  assert all(d['counters'][k]==v for k,v in ref['counters'].items() if k.startswith(('csb-','bcs5-')) or 'wait-timeout' in k)
 assert Path(n+'.ws').read_text().splitlines()[-1].startswith('END ')
for log in ('runs.log','direct.log'):
 v=[max(ast.literal_eval(l[8:])) for l in open(log) if l.startswith('samples ')]
 assert len(v)==4 and max(v)<90
 print(log,v)
