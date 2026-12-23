from pathlib import Path
import json,collections,q9,fast,activity,audit
earlier=audit.read(next(Path('..').glob('219-*/burst-after.json')))
d=[audit.check(f+'.json') for f in ('preflight','confirm','monitor-before','monitor-after')]
for a,b in zip([earlier]+d,d):
 print('delta',*[b['counters']['perf-rb-submits-'+k]-a['counters']['perf-rb-submits-'+k] for k in ('rcs','ccs','bcs')])
ev=q9.merge([(Path(f'recent{i}a.q9').read_bytes(),Path(f'recent{i}b.q9').read_bytes()) for i in range(4)])
print('recent',ev[0].seq,ev[-1].seq,collections.Counter((v.engine,v.kind) for v in ev))
for path in sorted(Path('.').glob('recent*.csb')):
 n,f,h=fast.scan(path.read_bytes());assert not f and not h
 print(path,n,len(activity.records(path)))
print('replay',Path('replay.log').read_text().count('Q9 slot 5 PASS'))
print('monitor',Path('monitor.log').read_text().splitlines()[-7:])
