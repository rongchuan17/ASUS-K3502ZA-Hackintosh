import json,statistics
r=[json.loads(l) for l in open('counters.jsonl')]
print('start',r[0]['at'],'end',r[-1]['ms'],'count',len(r))
for k in ('perf-rb-submits-ccs','perf-rb-submits-rcs','perf-rb-submits-bcs','rec-resets','wake-timeout-count','ccs-resume-notifies','ccs-duplicate-null','stranded-null-timeouts','rcs-idle-wait-timeouts','gt-busy-pct','gt-cur-floor-mhz'):
 v=[x['xe'][k] for x in r]
 print(k,'first',v[0],'last',v[-1],'min',min(v),'max',max(v),'median',statistics.median(v))
