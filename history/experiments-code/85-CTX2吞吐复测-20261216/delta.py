from pathlib import Path
import json,sys
tot=[0]*6
for p in sorted(Path('.').glob('?[Cc]-after.json')):
 if not p.stat().st_size:continue
 n=p.name[:2]
 a,b=[json.loads(Path(n+'-'+k+'.json').read_text()) for k in ('before','after')]
 assert all(t['session']=='3BA4DC44-3176-4992-B48F-D8C4ED165AC7' and not t['issues'] and not t['observations'] for t in (a,b))
 def diff(k):return b['counters'][k]-a['counters'][k]
 print(n,'engine',*[diff('perf-rb-submits-'+q) for q in ['rcs','ccs','bcs']])
 print("ctx2", {k:diff(k) for k in b["counters"] if k.startswith("ctx2-")})
 for i,t in enumerate(['init','slot']):
  c,elapsed,f,rep,bad=[diff('ctx1-'+t+'-'+s) for s in ['calls','elapsed-ns','flush-ns','repairs','invalid']]
  assert elapsed>=f>=0 and c>=rep>=0 and not bad
  print(t,c,round(elapsed/1e6,3),round(f/1e6,3),rep)
  if n.endswith('c'):continue
  for j,val in enumerate([c,elapsed,f]):tot[3*i+j]+=val
print('total',tot)
