from pathlib import Path
import json,sys,re
from collections import Counter
p=Path('证据',sys.argv[1] if len(sys.argv)>1 else 'soak')
rd=lambda n:[json.loads(x) for x in (p/n).read_text().splitlines() if x.endswith('}')]
t=rd('thermal.jsonl')
print(t[-1]['wall'],round(t[-1]['s']),t[-1]['task'],'temp',t[-1]['temp'],'max', max(x['temp'] for x in t), 'cool',sum(x['task']=='cool' for x in t))
runs=rd('runs.jsonl')
for v in 'ABC':
    jobs=[j['vals'] for j in runs if j['v']==v and j['exe']=='eight']
    fr=[j['vals'] for j in runs if j['v']==v and j['exe']=='frames']
    print(v,len(jobs),'checks',int(sum(x['checked'] for x in jobs)), 'max',max((x['max'] for x in jobs),default=0),'ge50',int(sum(x['ge50'] for x in jobs)), 'frames',int(sum(x['hits'] for x in fr)),int(sum(x['frames'] for x in fr)))
    mem=(p/('memory-'+v+'.log')).read_text().splitlines()
    idle=[dict(re.findall(r'(\w+)=(\d+)',x)) for x in mem if 'phase=idle' in x]
    if idle:print('idle',len(idle),'gpu',Counter(x['gpu'] for x in idle).most_common(4),'last',*[idle[-1][k] for k in ('rss','footprint','malloc','blocks','textures','heaps')],'nonzero',sum(x['textures']!='0' or x['heaps']!='0' for x in idle),'wrong',sum(int(x.split('wrong=')[1]) for x in mem if x.startswith('DRAW ')))
print('incomplete',len(list(p.glob('*incomplete*.log'))))
print((p.with_suffix('.log')).read_text().splitlines()[-1][:140])
