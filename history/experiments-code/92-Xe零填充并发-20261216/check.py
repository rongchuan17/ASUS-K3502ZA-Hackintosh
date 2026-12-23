from guard import *
import time,contextlib
for i in range(2):
 with open('verify%d.json'%i,'x') as f,contextlib.redirect_stdout(f):rc=main('bcs5-ctx2-q1')
 d=json.loads(Path('verify%d.json'%i).read_text())
 print(d['session'],d['issues'],d['observations'], {k:v for k,v in d['counters'].items() if k.startswith(('csb-','perf-rb-submits-total','bcs5-count','rcs-q-no-progress'))})
 if i==0:time.sleep(6)
