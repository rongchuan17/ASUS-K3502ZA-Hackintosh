"""Observe front application category while the regular project test runs uninterrupted."""
from daily import *
def batch(name):
 if (e/name).exists():raise FileExistsError(name)
 s=checked()
 if s['thermal']['temp']>86 or s['mode']['high_pri_credits']!=16:raise RuntimeError('check baseline or wait for cooling')
 with (e/(name+'-focus.log')).open('x') as ff:
  proc=sp.Popen([str(f/'focus'),'220'],stdout=ff)
  try:
   time.sleep(2)
   if not (e/(name+'-focus.log')).read_text().strip().endswith(' chat'):raise RuntimeError('front changed')
   # One invocation, no per-round redraw requests from the diagnostic user interface.
   run(name,['quiet','heavy','heavy','heavy'])
  finally:
   if proc.poll() is None:proc.terminate()
   proc.wait(timeout=4)
if __name__=='__main__':batch('chat-batch')
