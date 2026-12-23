from reader import fetch
from observed import *
import select
n=sys.argv[1]
check(n+'-before')
def cool():
 ts=[]
 for i in range(480):
  h=temp();ts.append(h);print('idle',i,h,flush=True)
  if len(ts)>=21 and max(ts[-21:])<=75 and sum(ts[-21:])<=68*21 and max(ts[-5:])<=65:return
  time.sleep(.25)
 raise RuntimeError('warm')
import struct
def snap(f):
 b=fetch(1);f.write(b);f.flush()
 assert not struct.unpack_from('<I',b,20)[0]
def sample(tag):
 h=temp();print(tag,h,flush=True)
 if h>=90:raise RuntimeError('thermal stop')
 return h
def waitline(p,tag):
 start=time.monotonic()
 while True:
  sample(tag)
  if time.monotonic()-start>10:raise TimeoutError(tag)
  if select.select([p.stdout],[],[],.01)[0]:
   line=p.stdout.readline()
   if not line:raise RuntimeError((tag,p.poll()))
   return line
try:
 cool()
 with open(n+'.txt','xb') as out,open(n+'.err','xb') as err,sp.Popen(['./paced','2048'],stdin=sp.PIPE,stdout=sp.PIPE,stderr=err) as p:
  try:
   assert waitline(p,'compile')==b'ready\n'
   for i in range(-1,18):
    print('batch',i,flush=True);cool()
    tag=n+str(i)
    with open(tag+'.bin','xb') as f:
     snap(f)
     if sample('start')>68:raise RuntimeError('rebound')
     p.stdin.write(b'g');p.stdin.flush()
     line=waitline(p,'render')
     out.write(line);out.flush()
     snap(f)
     assert int(line.split()[0])==i
     for _ in range(10):
      time.sleep(.025);sample('post')
     snap(f)
    time.sleep(.35);check(tag)
   assert p.wait(timeout=3)==0
   print('exit 0')
  finally:
   if p.poll() is None:p.terminate()
   p.wait(timeout=3)
finally:
 time.sleep(.7);check(n+'-after')
