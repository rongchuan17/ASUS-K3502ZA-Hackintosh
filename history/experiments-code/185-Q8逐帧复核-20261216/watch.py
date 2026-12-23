from observed import *
for n in sys.argv[1:]:
 check(n+'-before')
 for _ in range(45):
  if temp()<78:break
  time.sleep(1)
 else:raise RuntimeError('warm')
 ts=[]
 with open(n+'.ws','xb') as f,sp.Popen(['./times','4'],stdout=f) as p:
  try:
   while p.poll() is None:
    ts.append(temp())
    if ts[-1]>=90:raise RuntimeError('heat')
    time.sleep(.025)
   assert p.returncode==0
  finally:
   if p.poll() is None:p.terminate()
   print(n,max(ts),flush=True)
   check(n+'-after')
 time.sleep(3)
