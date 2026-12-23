from observed import *
import ast
ref=json.load(open('boot.json'))
for n in ['p0','r1','r0','p1']:
 for stage in ['before','ready','after']:
  d=json.load(open(n+'-'+stage+'.json'))
  assert d['session']==ref['session'] and not d['issues'] and not d['observations'] and not d['rare']['faultCount']
  assert all(d['counters'][k]==v for k,v in ref['counters'].items() if k.startswith(('csb-','bcs5-')) or 'wait-timeout' in k)
  assert d['q7']['display']['rows'] and d['q7']['push']['rows']
  if stage=='ready':base=d
 print(n,d['gt1']['changed'],[x-y for x,y in zip(d['phase']['calls'],base['phase']['calls'])])
print([max(ast.literal_eval(l[8:])) for l in open('p0.log') if l.startswith('samples ')])
