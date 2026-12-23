from observed import *
n=sys.argv[1]
check(n+'-before')
ts=[]
for i in range(240):
 ts.append(temp());print(ts[-1],flush=True)
 if len(ts)>=5 and max(ts[-5:])<=65:break
 time.sleep(1)
else:raise RuntimeError('warm')
with open(n+'.txt','x') as f,sp.Popen(['./tiles','2048'],stdout=f) as p:
 try:
  start=time.monotonic()
  while p.poll() is None:
   ts.append(temp());print(ts[-1],flush=True)
   assert ts[-1]<90 and time.monotonic()-start<10
   time.sleep(.025)
  assert p.returncode==0
 finally:
  if p.poll() is None:p.terminate()
  print(ts)
  time.sleep(.7)
  check(n+'-after')
