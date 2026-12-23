import json,sys
a,b=[json.load(open(p+'.json')) for p in sys.argv[1:]]
print(a['time'],b['time'],b['issues'],b['observations'])
assert a['session']==b['session']
for k,v in b['counters'].items():
 if k.startswith(('csb-','bcs5-','gt-','q1-rcs-le','q1-ccs-le','perf-rb-submits-','rcs-q-no-progress','wake-timeout','rec-resets','slot1-','ctx1-')) and v!=a['counters'][k]:print(k,a['counters'][k],v,v-a['counters'][k])
