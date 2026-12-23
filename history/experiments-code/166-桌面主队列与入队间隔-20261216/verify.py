import json,ast
from pathlib import Path
from offset import main
L=[]
for n in ('c0','c1'):
 d=json.load(open(n+'-after.json'))
 assert d['session']==json.load(open('after.json'))['session']
 assert d['issues']==[] and d['rare']['faultCount']==0
 assert len(Path(n+'.txt').read_text().splitlines())==168
 assert Path(n+'.ws').read_text().splitlines()[-1].startswith('END ')
 L.extend(main(n)[True,True])
assert len(L)==15 and all(x[4]>1000 and x[1]>250 and x[0]>5800 and 0<=x[3]<200 for x in L)
print('peak temperatures',[max(ast.literal_eval(x[8:])) for x in open('run.log') if x.startswith('samples ')])
