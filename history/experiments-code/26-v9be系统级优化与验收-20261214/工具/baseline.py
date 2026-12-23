"""Observe front application category while the regular project test runs uninterrupted."""
from daily import *
def batch(name):
 if (e/name).exists():raise FileExistsError(name)
 s=checked()
 if s['mode']['high_pri_credits']!=16:raise RuntimeError(s['mode'])
 for _ in range(36):
  t=rapl()['temp'];print('pre',t,flush=True)
  if t<=86:break
  time.sleep(5)
 else:raise RuntimeError('no cool start')
 with (e/(name+'-focus.log')).open('x') as ff:
  proc=sp.Popen([str(f/'focus'),'220'],stdout=ff)
  try:
   time.sleep(2)
   if proc.poll() is not None:raise RuntimeError("no focus log")
   # One invocation, no per-round redraw requests from the diagnostic user interface.
   run(name,['quiet','heavy','heavy','heavy'])
  finally:
   if proc.poll() is None:proc.terminate()
   proc.wait(timeout=4)
if __name__=='__main__':batch('bc-wide')
