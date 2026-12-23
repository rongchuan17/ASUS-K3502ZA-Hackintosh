import sys,json
for n in sys.argv[1:]:
 a,b=[json.load(open(n+'-'+suffix+'.json')) for suffix in ('ready','after')]
 print(n,a['session']==b['session'],b['issues'],b['rare']['faultCount'],b['gt1']['changed'])
 for k in ['ctx1-slot-calls','ctx1-slot-flush-ns','ctx1-slot-elapsed-ns','slot1-notram','ctx1-init-calls','ctx1-init-flush-ns','slot1-target','slot2-accepted']:
  print(k,b['counters'][k]-a['counters'][k])
 print('page',b['trace']['invalid_page']-a['trace']['invalid_page'])
