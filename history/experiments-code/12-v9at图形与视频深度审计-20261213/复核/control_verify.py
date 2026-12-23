from pathlib import Path
import json
e=Path(__file__).resolve().parents[1]/'证据'
def sessions(file):
 rows=[]
 for line in (e/(file+'.txt')).read_text().splitlines():
  if line.startswith('codec='):rows.append({'enc':dict(i.split('=',1) for i in line.split()),'frames':[]})
  if line.startswith('score '):rows[-1]['score']=line
  if line.startswith('f '):rows[-1]['frames'].append(line)
 return rows
prev=sum([sessions(n) for n in ('rate','rate-simple','rate-reverse','qp0','qp1','qp2','size')],[])
control=sessions('clean')
control[4:4]=sessions('clean-repeat')
extra=[a for a in control if a['enc']['case']=='0']
assert len(extra)==2 and extra==[a for a in sessions('rate') if a['enc']['case']=='0']
prev,control=([a for a in data if a['enc']['case']=='4'] for data in [prev,control])
assert len(prev)==len(control)==13
for a,b in zip(prev,control):
 assert a['enc'].pop('change')=='0' and b['enc'].pop('change')=='-1'
 assert a==b and len(b['frames'])==int(b['enc']['encoded'])
state=max((json.loads((e/n).read_text()) for n in ['after-repeat.json','after-clean.json']),key=lambda d:d['time'])
assert state['gpu']['xe-gpu-reset-diag-count']==state['gpu']['xe-rec-resets']==0 and state['trace']['asus-ui-timeout-v1']['next']==1 and not state['reports_since_boot']
assert (e/'identity-before.txt').read_bytes()==(e/'identity-clean.txt').read_bytes()
print('matching_sessions',len(control),'frames',sum(len(i['frames']) for i in control),'time',state['time'])
