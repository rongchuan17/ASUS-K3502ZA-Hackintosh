from observed import *
for n in sys.argv[1:]:
 mode=int(n[-1])
 env=dict(os.environ,V9MTL_INITFIX_LOG="1")
 check(n+'-before')
 temps=[]
 for _ in range(120):
  temps.append(temp());print(temps[-1],flush=True)
  if len(temps)>=5 and max(temps[-5:])<=65:break
  time.sleep(1)
 else:raise RuntimeError('warm')
 check(n+'-ready')
 for _ in range(40):
  if temp()<=65:break
  time.sleep(.25)
 else:raise RuntimeError("warm after check")
 print('start',temps[-4:],flush=True)
 ts=[]
 ws=open(n+".ws","x")
 proc=sp.Popen(["./times","5"],stdout=ws)
 try:
  with open(n+'.panel','x') as f,open(n+'.display','x') as d,sp.Popen(['./handoff',n[0].upper()],stdout=f,stderr=d) as panel:
   try:
    start=time.monotonic()
    def sample():
     ts.append(temp())
     if ts[-1]>=90 or time.monotonic()-start>8:raise RuntimeError('stop')
     time.sleep(.025)
    while "ready" not in Path(n+'.display').read_text():
     assert panel.poll() is None
     sample()
    with open(n+'.txt','x') as out, open(n+'.err','x') as err,sp.Popen(['./four',str(mode)],env=env,stdout=out,stderr=err) as p:
     try:
      while p.poll() is None:sample()
      assert not p.returncode and len(Path(n+'.txt').read_text().splitlines())==168,p.returncode
     finally:
      if p.poll() is None:p.terminate()
    while panel.poll() is None:sample()
    assert panel.returncode==0
    assert sum(float(l.split()[5])>0 for l in Path(n+'.panel').read_text().splitlines())>100
   finally:
    if panel.poll() is None:panel.terminate()
 finally:
  print('samples',ts,flush=True)
  time.sleep(.7)
  check(n+'-after')
  assert proc.wait(timeout=6)==0
  ws.close()

