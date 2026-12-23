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
try:
 cool()
 with open(n+'.txt','xb') as out,open(n+'.err','xb') as err,sp.Popen(['./tiles','2048'],stdin=sp.PIPE,stdout=sp.PIPE,stderr=err) as p:
  try:
   start=time.monotonic()
   while True:
    h=temp(); print('compile',h,flush=True)
    if h>=90 or time.monotonic()-start>10:raise RuntimeError('compile stop')
    if select.select([p.stdout],[],[],.025)[0]:break
   assert p.stdout.readline()==b'ready\n'
   cool()
   ring=open(n+'.bin','xb')
   ring.write(fetch(1))
   last=time.monotonic()
   start=time.monotonic();p.stdin.write(b'g');p.stdin.flush()
   while p.poll() is None:
    h=temp();print('render',h,flush=True)
    if h>=90 or time.monotonic()-start>10:raise RuntimeError('render stop')
    if time.monotonic()-last>.075:
     ring.write(fetch(1));last=time.monotonic()
    time.sleep(.025)
   ring.write(fetch(1));ring.close()
   print('exit',p.returncode,flush=True)
   assert p.returncode==0
  finally:
   if p.poll() is None:p.terminate()
   p.wait(timeout=3)
   out.write(p.stdout.read())
finally:
 time.sleep(.7);check(n+'-after')
