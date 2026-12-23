"""Only supervise a new session created for our own test. Never attach to a PID."""
from pathlib import Path
import select,os,signal,time,json,math,subprocess
keys=('wake-timeout-count','rec-resets','rec-801-seen','gpu-reset-diag-count')
def reason(r,prev=None):
 if not isinstance(r,dict):return 'invalid'
 vals=(*keys,'temp','wall','t')
 if any(type(r.get(k)) not in (float,int) or not math.isfinite(r[k]) for k in vals):return 'missing'
 for k in keys:
  if r[k]!=0:return k
 if r['temp']>=97:return 'thermal'
 if r['temp']<=0:return 'sensor'
 if prev is not None and not .3<r['t']-prev['t']<2:return 'interval'
 return None
def summarize(path):
 rows=[];faults=[];prev=None
 for n,line in enumerate(path.read_text().splitlines(),1):
  try:r=json.loads(line)
  except ValueError:r={}
  issue=reason(r,prev)
  if issue:faults.append(dict(line=n,reason=issue,wall=r.get('wall') if isinstance(r,dict) else None))
  if prev is not None and issue not in ('missing','invalid','interval') and not .3<r['t']-prev['t']<2:
   faults.append(dict(line=n,reason='interval',wall=r['wall']))
  prev=r if issue not in ('missing','invalid') else None
  rows.append(r)
 if len(rows)<2:faults.append(dict(reason='incomplete'))
 return dict(samples=len(rows),first=faults[0] if faults else None,issues=faults,
             timing_valid=not any(x['reason'] in ('interval','invalid','missing','incomplete') for x in faults))
def preflight(folder):
 # An incident remains open across reboot. A new campaign must have its own directory.
 if any((folder/n).exists() for n in ['postfault.json','incident.json','STOP.json']):
  raise RuntimeError('P0: campaign closed')
def stop(p):
 # p is our unreaped session leader. No targets supplied by files or by the user.
 try:os.killpg(p.pid,signal.SIGTERM)
 except ProcessLookupError:pass
 try:p.wait(timeout=.4)
 except subprocess.TimeoutExpired:
  os.killpg(p.pid,signal.SIGKILL)
  p.wait(timeout=2)
def watch(argv,path,folder,timeout):
 preflight(folder)
 if path.exists():raise FileExistsError(path)
 queue=select.kqueue()
 p=subprocess.Popen(argv,start_new_session=True)
 start=last=time.monotonic();prev=None;offset=0;failure='interrupted'
 try:
  queue.control([select.kevent(p.pid,filter=select.KQ_FILTER_PROC,flags=select.KQ_EV_ADD|select.KQ_EV_ONESHOT,fflags=select.KQ_NOTE_EXIT)],0,0)
  exited=False
  while True:
   if path.exists():
    with path.open('rb') as f:
     f.seek(offset)
     for line in f:
      if not line.endswith(b'\n'):break
      offset+=len(line)
      try:r=json.loads(line)
      except ValueError:raise RuntimeError('invalid')
      problem=reason(r,prev)
      if problem:raise RuntimeError(problem)
      prev=r;last=time.monotonic()
   now=time.monotonic()
   if now-last>2.5 or now-start>timeout:raise RuntimeError('stale')
   # NOTE_EXIT keeps the leader unreaped until cleanup.
   if exited:
    if prev is None or path.stat().st_size!=offset:raise RuntimeError('incomplete')
    summary=summarize(path)
    if summary['first']:raise RuntimeError(summary['first']['reason'])
    if event.data!=0:raise RuntimeError('test failed')
    if p.wait()!=0:raise RuntimeError('test failed')
    return
   ready=queue.control([],1,.05)
   if ready:exited=True;event=ready[0]
 except BaseException as ex:
  failure=str(ex) or type(ex).__name__
  try:
   if p.returncode is None:stop(p)
  finally:
   (folder/'STOP.json').write_text(json.dumps(dict(reason=failure,wall=time.time(),offset=offset))+'\n')
  raise
 finally:queue.close()
