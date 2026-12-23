from reader import *
import sys,json
from pathlib import Path
def save(p,b):
 with p.open('xb') as f:f.write(b)
def capture(path,span):
 path.mkdir()
 epoch0=fetch(0);save(path/'begin.epoch',epoch0)
 count=epoch(epoch0)
 start=time.monotonic()
 stop=start+span;last=0;until=0;index=0;cpu=time.process_time()
 while time.monotonic()<max(stop,until):
  now=time.monotonic()
  if now-last>=.08:
   latest=fetch(0);last=now
   if epoch(latest)!=count:
    count=epoch(latest);print('wake',count,now-start,flush=True)
    save(path/('%08d.epoch'%count),latest)
    until=min(now+2.5,stop+3)
  if now<until:
   b=fetch(1)
   save(path/('%08d-%06d.bin'%(count,index)),b);index+=1
   time.sleep(.03)
  else:time.sleep(.09)
 save(path/'end.epoch',fetch(0))
 print('elapsed',time.monotonic()-start,'cpu',time.process_time()-cpu,'samples',index)
if __name__=='__main__':capture(Path(sys.argv[1]),min(300,int(sys.argv[2])))
