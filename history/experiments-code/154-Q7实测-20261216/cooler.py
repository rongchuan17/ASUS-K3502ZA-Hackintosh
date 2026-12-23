from observed import *
for n in sys.argv[1:]:
 check(n+'-before')
 a=[]
 for i in range(120):
  a.append(temp())
  if len(a)>=5 and max(a[-5:])<=65:break
  time.sleep(1)
 else:raise RuntimeError('warm')
 print(n,'start',a[-4:],flush=True)
 ts=[]
 try:
  with open(n+'.panel','x') as f,open(n+'.display','x') as err,sp.Popen([glob.glob('../122-*/display')[0],'C'],stdout=f,stderr=err) as p:
   try:
    start=time.monotonic()
    def sample():
     ts.append(temp())
     if ts[-1]>=90 or time.monotonic()-start>9:raise RuntimeError('stop')
     time.sleep(.025)
    while 'ready' not in Path(n+'.display').read_text():
     assert p.poll() is None
     sample()
    with open(n+'.ws','x') as w,sp.Popen([glob.glob('../113-*/times')[0],'4'],stdout=w) as m:
     try:
      while p.poll() is None or m.poll() is None:sample()
      assert not p.returncode and not m.returncode
     finally:
      if m.poll() is None:m.terminate()
   finally:
    if p.poll() is None:p.terminate()
 finally:
  print(n,'peak',max(ts or [0]),flush=True)
  time.sleep(.7)
  check(n+'-after')
