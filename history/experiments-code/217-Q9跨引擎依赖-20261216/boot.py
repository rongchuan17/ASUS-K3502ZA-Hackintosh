import contextlib,json,sys,time
from pathlib import Path
import guard,q9
out=Path(sys.argv[1]);out.mkdir()
ref=json.load(open(next(Path('..').glob('218-*/before.json'))))
with (out/'health.json').open('x') as log,contextlib.redirect_stdout(log):
 status=guard.main('bcs5-ctx2-q5-slot3-gt1-q6-q7-w1-q8-w2-q9')
d=json.loads((out/'health.json').read_text())
print('guard',d['time'],d['session'],d['expectedUUID'],d['q9'],d['issues'],d['observations'])
assert not status and d['session']!=ref['session'] and d['expectedUUID']=='470C0F62-EF88-3059-ACFB-E28CDF9CE8A9'
assert not d['w2'] and not d['rare']['faultCount'] and not d['counters']['gpu-reset-diag-count']
pairs=[]
for i in range(4):
 a,b=q9.read(),q9.read()
 (out/f'{i}a.bin').write_bytes(a);(out/f'{i}b.bin').write_bytes(b)
 pairs.append((a,b));time.sleep(.125)
ev=q9.merge(pairs)
from collections import Counter
print('Q9',len(ev),Counter((e.engine,e.kind) for e in ev))
b=q9.batches(ev)
print('matched batches',len(b),'encoded waits',len(list(q9.edges(ev))))
assert b and q9.header(pairs[-1][1])[0]>q9.header(pairs[0][0])[0]
