"""Run one short presentation measurement. Never changes mode, kext or libraries."""
from pathlib import Path
import sys,time,subprocess as sp,os
import energy,health
def run(out,kind):
 if kind not in ('still','scroll') or any(k.startswith(('DYLD_', 'V9MTL_', 'XE_')) for k in os.environ):
  raise RuntimeError('test options or environment')
 out.mkdir()
 before=health.snapshot(out/'before.json')
 if before['notes']:raise RuntimeError(before['notes'])
 try:
  with (out/'power').open('x') as log:
   def temp(label):
    z=energy.getenergy()
    print(label,*z,flush=True,file=log)
    return z[2]
   recent=[]
   for i in range(160):
    recent.append(temp('wait'))
    if len(recent)>=13 and max(recent[-13:])<=75 and sum(recent[-13:])<=68*13 and max(recent[-4:])<=65:break
    time.sleep(.25)
   else:raise RuntimeError('warm, no run')
   with (out/'frames').open('x') as f,(out/'meta').open('x') as g,sp.Popen(['./present',kind],stdout=f,stderr=g) as p:
    try:
     start=time.monotonic()
     while p.poll() is None:
      if temp('active')>=90 or time.monotonic()-start>12:raise RuntimeError('thermal or time stop')
      time.sleep(.05)
     if p.returncode:raise RuntimeError(('exit',p.returncode))
     for i in range(5):
      time.sleep(.05)
      if temp('post')>=90:raise RuntimeError('post thermal stop')
    finally:
     if p.poll() is None:p.terminate()
     p.wait(timeout=4)
 finally:
  time.sleep(1.15)
  after=health.snapshot(out/'after.json')
  if before['boot']!=after['boot'] or after['notes']:raise RuntimeError('health change')
 (out/'ok').write_text(kind+'\n')
 print(out,(out/'meta').read_text(),flush=True)
if __name__=='__main__':run(Path(sys.argv[1]),sys.argv[2])
