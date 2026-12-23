from pathlib import Path
import json
prev=None
for f in ['boot','start','end','trial-before','trial-after']:
 if not Path(f+'.json').exists():continue
 d=json.load(open(f+'.json'))
 assert d['session']=='AD8F1333-4635-4DBF-A488-AC43FEA9D1F1'
 assert d['expectedUUID']=='7C981AB8-AD78-310A-B3B1-8DACFDE6D170'
 assert d['tag']==['v9bf2-bcs5-ctx2-q5-slot3-gt1-q6-q7-w1-q8-w2']
 assert not d['issues'] and d['w2']==[] and not d['rare']['faultCount']
 vals=[d['q8'][-1][0]]+[d['counters']['perf-rb-submits-'+k] for k in ('rcs','ccs','bcs')]
 print(f,d['time'],vals,'change', [a-b for a,b in zip(vals,prev)] if prev else '-')
 if prev:assert all(a>=b for a,b in zip(vals,prev))
 prev=vals
