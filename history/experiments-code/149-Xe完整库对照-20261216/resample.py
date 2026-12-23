from cool import *
ref=json.load(open('b0-after.json'))
for i in range(2):
 name=sys.argv[1]+str(i)
 with open(name+'.json','x') as f,contextlib.redirect_stdout(f):rc=main('bcs5-ctx2-q5-slot3-gt1-q6')
 d=json.load(open(name+'.json'))
 delta={k:v for k,v in d['counters'].items() if (k.startswith(('csb-','bcs5-')) or 'wait-timeout' in k) and v!=ref['counters'][k]}
 print(name,d['time'],d['issues'],d['observations'],delta,d['rare']['faultCount'],d['q6']['excluded'],flush=True)
 assert not rc and d['session']==ref['session'] and not delta and d['observations']==ref['observations'] and not d['rare']['faultCount']
 if i==0:time.sleep(6)
