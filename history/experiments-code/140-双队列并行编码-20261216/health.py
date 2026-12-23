import json,sys,ast
for f in sys.argv[1:]:
 d0,d1=[json.load(open(f+'-'+s+'.json')) for s in ['ready','after']]
 temp=open(f+'.log').read().split('samples ')[1].splitlines()[0]
 c=d1['counters']
 print(f,max(ast.literal_eval(temp)),d1['gt1'],d1['rare']['faultCount'],d1['issues'])
 for k in ('ctx1-slot-calls','ctx1-slot-flush-ns','slot1-notram','slot1-target','ctx1-init-calls'):
  print(k,c[k]-d0['counters'][k])
 print([(k,c[k]) for k in c if ('wait-timeout' in k or k.startswith(('csb-','bcs5-'))) and c[k]!=d0['counters'][k]])
