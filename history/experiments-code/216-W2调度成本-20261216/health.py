import json
a,b=[json.load(open(t+'.json')) for t in ('pre','post')]
for v in [a,b]:
 assert v['session']==a['session'] and v['expectedUUID']=='7C981AB8-AD78-310A-B3B1-8DACFDE6D170'
 assert not v['issues'] and not v['w2'] and not v['rare']['faultCount'] and v['counters']['bcs5-count']==v['counters']['bcs5-confirmed']==1
 assert not v['counters']['gpu-reset-diag-count']
print(a['time'],b['time'])
for k,v in a['counters'].items():
 n=b['counters'][k]-v
 if k.startswith(('csb-','bcs5-')) or 'wait-timeout' in k:assert not n,k
 if k.startswith(('perf-rb-submits-','q1-peer','rcs-q-','q1-busyentry','q1-selected','rcs-single-el-')):print(k,n)
