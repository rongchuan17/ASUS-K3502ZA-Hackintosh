"""Paired, phase-controlled diagnostic. Never counted as native acceptance."""
from mix import *
from trace_analysis import analyze
from contextlib import contextmanager,ExitStack
@contextmanager
def child(cmd,output,environment):
 with output.open('x') as fp:
  p=sp.Popen(cmd,stdout=fp,stderr=sp.STDOUT,env=v.dc.clean_env(environment))
  try:yield p
  finally:
   if p.poll() is None:p.terminate();p.wait(timeout=6)
def one(d,arm):
 d.mkdir()
 a=verify(16);save(d/'start.json',a)
 for _ in range(35):
  if rapl()['temp']<=88:break
  time.sleep(1)
 else:raise RuntimeError('heat')
 with ExitStack() as stack:
  def start(cmd,log,driver=False):
   return stack.enter_context(child(cmd,d/log,env(arm) if driver else {}))
  watch=start([f/'meter','30'],'samples.jsonl')
  focus=start([f/'focus','30'],'focus.log')
  wk=start([v.dc.WORKER,'--seconds','26','--intensity','heavy','--trace-csv',d/'worker.csv'],'worker.log',True)
  time.sleep(.65)
  check(wk.poll() is None,'worker')
  probe=start([tool/'fixed','--mode','12','--buffers','3','--max-inflight','1','--dl-latency','1.00','--slack-periods','2.00','--seconds','20','--min-dur-mult','1.200','--settle-sec','.400','--csv',d/'frames.csv'],'probe.log',True)
  check(probe.wait(timeout=45)==0 and wk.wait(timeout=18)==0,'process')
  check(watch.wait(timeout=15)==focus.wait(timeout=6)==0,'collector')
 save(d/'end.json',verify(16))
 z=analyze(d)
 expected='v4.20' if arm=='C' else 'v4.17'
 for p in ['probe','worker']:
  line=(d/(p+'.log')).read_text()
  check(re.findall(r'v9mtlinitfix (v[0-9.]+):[^ ]+ pid=\d+\] installed hooks',line)==[expected],p+' version')
 r=[x for x in rows(d/'frames.csv.ticks') if x['submitted']]
 check(all(abs(x['requested']-x['target']-.0125)<.00001 for x in r),'phase')
 z.update(arm=arm,version=expected,lead=round(stats.median(1000*(x['requested']-x['tick']) for x in r),3))
 save(d/'result.json',z)
 print(d.name,*[z[k] for k in ('he','hv','lag50','lag99','queue99','nonpositive','skipped','worker','lead','peak','pkg','chat','size')],flush=True)
 check(z['peak']<97,'heat')
 return z
if __name__=='__main__':
 d=out/sys.argv[1];d.mkdir()
 check(sha(lib)=='08de196c3f2d79f941d224b24f9ec867633341c653087cf603267623472d9bc4','driver')
 save(d/'initial.json',state())
 save(d/'hashes.json',{str(p):sha(p) for p in (tool/'fixed',tool/'phase.m',lib,v.dc.WORKER,f/'meter',f/'focus')})
 try:
  results=[one(d/(str(i+1)+x),x) for i,x in enumerate('ACCA')]
  table(d/'results.csv',results)
 finally:save(d/'final.json',state())
