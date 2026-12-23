from pathlib import Path
import struct,re,json,statistics as st
for p in sorted(Path('.').glob('?C-dual.bin')):
 n=p.name[:2]
 log=p.with_suffix('.log').read_text()
 v=re.search(r'v9mtlinitfix (v[0-9.]+):.*installed hooks',log)[1]
 builds=[tuple(map(int,b)) for b in re.findall(r'BUILD (\d+) (\d+) (\d+) (\d+)',log)]
 assert all(b[-1] for b in builds)
 t=int(re.search(r'STAGE 401 (\d+)',log)[1])
 data=list(struct.iter_unpack('<13Q',p.read_bytes()[20:]))
 assert len(data)==128
 print(n,v,'build ms', [round((b[2]-b[0])/1e6,3) for b in builds],'first compute commit ms',[round((x[3]-x[2])/1e6,3) for x in data[::32]])
 end=max(x[8] for x in data)
 print('stage401 to done ms',round((end-t)/1e6,3),'steady pairs/s',round(sum(x[8]>max(y[8] for y in data[::32]) for x in data)*1e9/(end-max(x[8] for x in data[::32]))))
 shown=sorted(set(float(l.split()[5]) for l in Path(n+'.txt').read_text().splitlines() if float(l.split()[5])>0))
 for ms in [250,1000]:
  gaps=[(b-a)*1000 for a,b in zip(shown,shown[1:]) if t<=b*1e9<t+ms*1e6]
  print(ms,'long/total',sum(g>12.5 for g in gaps),len(gaps),'peak',round(max(gaps,default=0),2),'covered',shown[-1]*1e9>=t+ms*1e6)
 a,b=[json.loads(Path(n+'-'+k+'.json').read_text()) for k in ['before','after']]
 assert not a["issues"]+b["issues"] and a["observations"]==b["observations"]
 print({k:b['counters'][k]-a['counters'][k] for k in 'perf-rb-submits-rcs perf-rb-submits-ccs perf-rb-submits-bcs csb-sem-fix-bcs rcs-q-no-progress bcs5-count wake-timeout-count rec-resets'.split()})
 gap,i=min((x[6]-x[5],i) for i,x in enumerate(data))
 print('min compute start - render end ns',gap,'queue/index',divmod(i,32),'since last build ns',data[i][0]-max(x[2] for x in builds))
 print('timing',re.search(r'TIMING .*',log)[0])
 print('Q3 phase delta', [y-x for x,y in zip(a["phase"]["calls"],b["phase"]["calls"])])
