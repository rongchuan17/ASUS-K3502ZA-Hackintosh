"""Offline fault replay. The children only write fixture files."""
from recovery_guard import *
from tempfile import TemporaryDirectory
import sys,datetime
d=Path(__file__).resolve().parents[1]/'证据'
def require(v):
 if not v:raise RuntimeError('test failed')
def blocked(folder):
 try:preflight(folder)
 except RuntimeError:return True
 return False
require(blocked(d))
res={}
for p in [*sorted((d/'reference').glob('[1-8][AC].jsonl')),d/'recovery.jsonl']:
 x=summarize(p)
 res[p.stem]=x
 print(p.stem,x['samples'],x['first'],x['timing_valid'])
require([k for k,v in res.items() if v['first']]==['4A','6C','recovery'])
require(res['6C']['first']['reason']=='thermal' and res['recovery']['first']['reason']=='wake-timeout-count' and not res['recovery']['timing_valid'])
x=json.loads((d/'recovery.jsonl').read_text().splitlines()[0])
y=dict(x,t=x['t']+1)
tests=[([x,y],None),([x,dict(y,temp=97)],'thermal'),([x,x],'interval'),([x,{}],'missing'),([x,dict(y,temp=0)],'sensor')]+[([x,dict(y,**{k:1})],k) for k in keys]
for pair,expected in tests:
 with TemporaryDirectory(dir=d) as tmp:
  folder=Path(tmp);sample=folder/'sample.jsonl'
  argv=[sys.executable,'-c','import sys,time,pathlib;pathlib.Path(sys.argv[1]).write_text(sys.argv[2]);time.sleep(float(sys.argv[3]))',str(sample),''.join(json.dumps(r)+'\n' for r in pair),'5' if expected else '.15']
  t=time.monotonic()
  try:watch(argv,sample,folder,8)
  except RuntimeError as e:require(str(e)==expected and blocked(folder))
  else:require(not expected and not blocked(folder))
  require(time.monotonic()-t<3)
res['mock_tests']=len(tests)
(d/'guard-replay.json').write_text(json.dumps(res,indent=2)+'\n')
print('mock cases passed',len(tests))
