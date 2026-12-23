from pathlib import Path
from statistics import median
for v in ['base','new']:
 for m in ['opt','san']:
  a=Path('证据/threads-'+v+'/'+m+'.log').read_text().splitlines()
  assert len(a)==24 and all(l.startswith('threads 8 completed 8 timeouts 0 condition_returns ') for l in a)
  r=[int(l.split()[-1]) for l in a]
  b=Path('证据/cross-'+v+'/'+m+'.log').read_text().splitlines()
  assert len(b)==15
  s=[int(l.split()[-1]) for l in b if l.startswith('reload 1 early 0')]
  assert len(s)==5
  print(v,m,'condition returns',min(r),median(r),max(r),'threshold change us',s,median(s))
for m in ['opt','san']:
 assert Path('证据/floors/'+m+'.log').read_text().startswith('PASS 32768')
 assert Path('证据/test1/'+m+'.log').read_text().strip().endswith('PASS')
 assert len(Path('证据/new/'+m+'.log').read_text().splitlines())==13
