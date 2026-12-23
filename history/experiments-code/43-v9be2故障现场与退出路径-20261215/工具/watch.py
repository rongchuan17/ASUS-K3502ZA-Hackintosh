"""Bounded, foreground, event-driven observer. No agents, device matching, or hardware tasks."""
from pathlib import Path
import os,re,selectors,sys,time,subprocess as sp,datetime as dt,json,hashlib,signal,tempfile
root=Path(__file__).resolve().parents[1]
v=next(root.parent.glob('41-v9be2跨队列*'))
collector=v/'工具/collect'
pred='process == "kernel" AND (eventMessage CONTAINS "GPURestartDequeued" OR eventMessage CONTAINS "GPURestartSkipped" OR eventMessage CONTAINS "GPURestartBegin" OR eventMessage CONTAINS "GPURestartEnd" OR eventMessage CONTAINS "Signaling hardware error on channel")'
pattern=re.compile(r'(?:GPURestart(Dequeued|Skipped|Begin|End) stampIdx=|Signaling hardware error on channel )(\d{1,2})\b')
def parse(line):
 if 'kernel[0:' not in line or '(IOAcceleratorFamily2)' not in line:return
 m=pattern.search(line)
 if not m:return
 if int(m[2])>63:return
 try:t=dt.datetime.strptime(line[:23],'%Y-%m-%d %H:%M:%S.%f')
 except ValueError:return
 return (t,m[1] or 'Signal',int(m[2]))
class Plan:
 def __init__(self):
  self.started={};self.lastskip={};self.counts={};self.n=0;self.last=None
 def event(self,now,kind,ch):
  # Track each channel separately. Duplicated timestamps and late lines are harmless.
  if self.last and now<self.last:return
  self.last=now
  if self.n>=24:return
  if ch not in self.started or (now-self.started[ch]).total_seconds()>=90:
   self.started[ch]=now;self.lastskip.pop(ch,None);self.counts[ch]=set()
  seen=self.counts[ch];tag=None
  if not seen:tag='entry'
  if kind=='End':tag='end'
  if kind=='Skipped':
   last=self.lastskip.get(ch)
   if last and 0<(now-last).total_seconds()<=15:tag='repeat'
   elif last!=now:tag='skip'
   self.lastskip[ch]=now
  if kind=='Begin' and not tag and 'end' not in seen:tag='begin'
  if not tag or tag in seen:return
  seen.add(tag);self.n+=1
  return '%02d-%s-%d'%(self.n,tag,ch)
def hashfile(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def verify():
 expect=next(line[:64] for line in (v/'SHA256SUMS.txt').read_text().splitlines() if line.endswith('  工具/collect'))
 if hashfile(collector)!=expect:raise ValueError('collector')
def sample(dest,name):
 dest=dest/name;dest.mkdir(mode=0o700)
 t0=time.monotonic_ns()
 try:
  p=sp.run([collector],cwd=dest,stdout=sp.PIPE,stderr=sp.PIPE,timeout=8)
  status=p.returncode
 except sp.TimeoutExpired:status=-1
 result=dict(status=status,ms=(time.monotonic_ns()-t0)/1e6,time=dt.datetime.now().isoformat(),sha={p.name:hashfile(p) for p in dest.glob('*.bin')})
 (dest/'receipt.json').write_text(json.dumps(result,indent=2))
 return result
def live(folder,limit):
 if not 1<=limit<=900:raise ValueError('duration')
 os.umask(0o077);verify()
 folder=Path(tempfile.mkdtemp(prefix='observe-',dir=folder))
 sid=sp.check_output(['/usr/sbin/sysctl','-n','kern.bootsessionuuid'],text=True).strip()
 start=time.monotonic();end=start+limit
 proc=sp.Popen(['/usr/bin/log','stream','--style','compact','--predicate',pred],stdout=sp.PIPE,stderr=sp.STDOUT)
 plan=Plan();tail=b'';records=[];lines=0;header=False;err='';rc=None
 def stop(signum,frame):raise KeyboardInterrupt
 signal.signal(signal.SIGTERM,stop)
 try:
  with selectors.DefaultSelector() as sel:
   sel.register(proc.stdout,selectors.EVENT_READ)
   before=sample(folder,'start')
   while time.monotonic()<end:
    if not sel.select(max(0,end-time.monotonic())):break
    chunk=os.read(proc.stdout.fileno(),32768)
    if not chunk:err='stream closed early';break
    parts=(tail+chunk).split(b'\n');tail=parts.pop()[-4096:]
    for data in parts:
     line=data.decode(errors='replace')
     if line.startswith('Filtering') or line.startswith('Timestamp'):header=True
     if 'log: ' in line[:12]:err=line[:170]
     evt=parse(line)
     if not evt:continue
     lines+=1;tag=plan.event(*evt)
     if tag:
      capture=sample(folder,tag)
      item=dict(tag=tag,type=evt[1],at=str(evt[0]),status=capture['status'],elapsed_ms=capture['ms'])
      records.append(item);(folder/'triggers.json').write_text(json.dumps(records,indent=2))
      print('GPU event',item,flush=True)
 except KeyboardInterrupt:err='interrupted'
 finally:
  rc=proc.poll()
  if rc is None:
   proc.terminate()
   try:proc.wait(timeout=3)
   except sp.TimeoutExpired:proc.kill();proc.wait(timeout=3)
  proc.stdout.close()
  after=sample(folder,'finish')
  import resource
  cost=resource.getrusage(resource.RUSAGE_CHILDREN)
  meta=dict(boot=sid,requested=limit,elapsed_s=time.monotonic()-start,header=header,matched=lines,early_returncode=rc,issue=err,captures=len(records),first=before['status'],last=after['status'],tool_cpu_s=time.process_time(),children_cpu_s=cost.ru_utime+cost.ru_stime)
  (folder/'session.json').write_text(json.dumps(meta,indent=2))
  print(folder.name,meta)
 if err or rc is not None or before['status'] or after['status']:raise RuntimeError('incomplete')
if __name__=='__main__':live(Path.cwd(),int(sys.argv[1]))
