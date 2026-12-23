from pathlib import Path
import json,re,ast,statistics
base=next(Path('..').glob('79-*'))
def metrics(p):
 l=p.read_text()
 assert 'v4.34:order ' in l and 'TIMING invalid=0 compute_start_before_render_end=0' in l and 'handoffs=3216' in l
 rev=int(re.search('KFIRST (.)',l)[1])
 start=int(re.search('STAGE 201 (.+)',l)[1])/1e9
 end=int(re.search('STAGE 300 (.+)',l)[1])/1e9
 cmds=[list(map(int,t.split()[1:])) for t in l.splitlines() if t.startswith('CMD ')]
 assert len(cmds)==16 and all(x[2]==rev for x in cmds if x[1]==0)
 y=[float(t.split()[5]) for t in (p.parent/(p.name[:2]+'.txt')).read_text().splitlines()]
 y=[t for t in y if start-.05<=t<=start+.2]
 return [rev,round((end-start)*1000,3),round(max(x[5]-x[4] for x in cmds if x[1]==0)/1e6,3),round(max(b-a for a,b in zip(y,y[1:]))*1e3,3)]
for root in [next(Path('..').glob('81-*')),Path('.')]:
 rows=[]
 for i in range(4,8):
  n=str(i)+'C'
  p=root/(n+'-dual.log')
  if not (root/(n+'-after.json')).exists():continue
  l=p.read_text()
  a,b=[json.loads((root/(n+'-'+tag+'.json')).read_text())['counters'] for tag in ['before','after']]
  def delta(key):return b[key]-a[key]
  start=int(re.search('STAGE 401 (.+)',l)[1])/1e9
  import struct
  data=list(struct.iter_unpack('<9Q',(root/(n+'-dual.bin')).read_bytes()[20:]))
  end=max(t[-1] for t in data)/1e9
  y=[float(t.split()[5]) for t in (root/(n+'.txt')).read_text().splitlines()]
  y=[t for t in y if start<=t<=end]
  gaps=[(v-u)*1000 for u,v in zip(y,y[1:])]
  row=metrics(p)[1:]+[delta('ctx1-'+k+'-flush-ns')/1e6 for k in ['init','slot']]+[1600/(end-start),max(gaps),sum(x>25 for x in gaps),len(gaps)]
  rows.append(row)
  print(root,n,*[round(x,3) for x in row])
 if rows:print('median duration post display init slot pairs/s steadyMax over25 count',*[round(statistics.median(x),3) for x in zip(*rows)])
