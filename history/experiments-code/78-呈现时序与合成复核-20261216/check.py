import json,re,ast
from pathlib import Path
total=0
for p in sorted(Path('.').glob('*-after.json')):
 n=p.name.split('-')[0];a,b=[json.loads(Path(n+'-'+k+'.json').read_text()) for k in ['before','after']]
 assert all(t['session']=='58355A89-F99D-4D11-8F8D-789A1085E8EA' and not t['issues'] and not t['observations'] for t in (a,b))
 if n=='6M':continue
 if n[-1].isupper():
  l=Path(n+'-dual.log').read_text()
  assert 'TIMING invalid=0 compute_start_before_render_end=0' in l and 'errors=0 wrong=0' in l and 'tmo=0 active=0 pending=0' in l
  total+=int(re.search('checked=(\\d+)',l)[1])
 print(n,*[b['counters'][k]-a['counters'][k] for k in ['perf-rb-submits-'+i for i in ('rcs','ccs','bcs')]+['bcs5-count','rcs-q-no-progress','rcs-q-empty-probes','rcs-q-nonempty-calls']])
print('total',total)
for f in ('idle','load','paired','readcost','stage','kernel','early'):
 print(f,[max(ast.literal_eval(t[6:]))for t in Path(f+'.log').read_text().splitlines() if t.startswith('temps ')])
