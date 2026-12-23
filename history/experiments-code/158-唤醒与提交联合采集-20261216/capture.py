from reader import *
from pathlib import Path
import json,sys,subprocess as sp
out=Path(sys.argv[1]);out.mkdir()
def save(p,b):
 with (out/p).open('xb') as f:f.write(b)
b=fetch(0);save('begin.epoch',b)
start=epoch(b)
assert start==epoch(Path('now0.bin').read_bytes())
print('ready',start,flush=True)
stop=time.monotonic()+180
while time.monotonic()<stop:
 b=fetch(0)
 if epoch(b)!=start:break
 time.sleep(.04)
else:raise TimeoutError('no new epoch')
t=time.monotonic()
save('wake.epoch',b)
print('epoch',epoch(b),flush=True)
i=0;job=None
while time.monotonic()-t<3:
 save('%04d.bin'%i,fetch(1));i+=1
 if time.monotonic()-t>1.15 and not job:
  job=sp.Popen([sys.executable,'-B','read.py',str(out/'early')])
 time.sleep(.02)
save('end.epoch',fetch(0))
print('snapshots',i,flush=True)
if job:print('early status',job.wait(timeout=40))
sp.run([sys.executable,'-B','read.py',str(out/'late')],check=True)
