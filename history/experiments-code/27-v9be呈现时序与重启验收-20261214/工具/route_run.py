"""Additional diagnostic. No change to current driver's global settings or reference score."""
from lib import *
from contextlib import ExitStack,contextmanager
@contextmanager
def child(cmd,output):
 with output.open('x') as fp:
  p=sp.Popen(cmd,stdout=fp,stderr=sp.STDOUT,env=v.dc.clean_env())
  try:yield p
  finally:
   if p.poll() is None:p.terminate();p.wait(timeout=6)
def diagnostic(d,n,heavy,seconds):
 d.mkdir()
 daily.e=w
 a=daily.checked();check(a['mode']==load(w/'be2-native/native-quiet-r1.conditions.json')['start']['mode'],'settings changed')
 save(d/'start.json',a)
 for _ in range(50):
  if rapl()['temp']<=92:break
  time.sleep(1)
 else:raise RuntimeError('no thermal headroom')
 with ExitStack() as stack:
  def start(cmd,out):return stack.enter_context(child(cmd,d/out))
  span=seconds+(10 if heavy else 6)
  watch=start([f/'meter',str(span)],'samples.jsonl')
  focus=start([f/'focus',str(span)],'focus.log')
  if heavy:
   worker=start([v.dc.WORKER,'--seconds',str(seconds+6),'--intensity','heavy','--trace-csv',d/'worker.csv'],'worker.log')
   time.sleep(.65)
   check(worker.poll() is None,'worker exited early')
  p=start([h/'route','--mode','12','--buffers','3','--max-inflight',str(n),'--dl-latency','1.00','--slack-periods','2.00','--seconds',str(seconds),'--min-dur-mult','1.200','--settle-sec','.400','--csv',d/'frames.csv']+(['--direct'] if d.name.endswith('D') else []),'probe.log')
  check(p.wait(timeout=seconds+25)==0,'probe exit')
  if heavy:check(worker.wait(timeout=16)==0,'worker exit')
  check(watch.wait(timeout=15)==focus.wait(timeout=6)==0,'sampler')
 b=daily.checked();save(d/'end.json',b)
 check(a['mode']==b['mode'] and a['boot']==b['boot']==boot,'drift')
 from route_analysis import analyze
 result=analyze(d)
 save(d/'result.json',result)
 print(d.name,result,flush=True)
 check(result['peak']<97,'heat')
def run():
 root=j/sys.argv[1];root.mkdir()
 save(root/'start.json',session())
 save(root/'hashes.json',{str(p):sha(p) for p in (h/'route',h/'route.m',v.dc.WORKER,f/'meter',f/'focus')})
 try:
  for idx,c in enumerate('RDDR'):
   diagnostic(root/(str(idx+1)+c),1,True,20)
 finally:save(root/'final.json',session())
if __name__=='__main__':run()
