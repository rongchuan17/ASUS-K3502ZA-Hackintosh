from observed import *
for n in sys.argv[1:]:
 mode=int(n[-1])
 trial=Path('trial/libxedrv.dylib').resolve()
 original=Path('/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/libxedrv.dylib')
 alt=n.startswith('x')
 assert hashlib.sha256(trial.read_bytes()).hexdigest()=='0568c37f48ad70351267df98953f906561a5d7c9904e99a1e344d35e9399b2e6'
 assert hashlib.sha256(original.read_bytes()).hexdigest()=='89e6a0e0278c7b544ee760d75ff035d47ffbfb72558976901264cd44f61a882f'
 env=dict(os.environ,XE_EXPECT=str(trial if alt else original))
 if alt:env['DYLD_LIBRARY_PATH']=str(trial.parent)
 check(n+'-before')
 temps=[]
 for _ in range(120):
  procs=sp.check_output(['ps','-A','-o','pcpu=,comm='],text=True)
  load=sum(float(x.split()[0]) for x in procs.splitlines() if x.endswith('MTLCompilerService'))
  heat=temp()
  print(n,heat,load,flush=True)
  if load>=10:temps.clear();time.sleep(1);continue
  temps.append(heat)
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
 def sample(limit):
  ts.append(temp())
  if ts[-1]>=90 or time.monotonic()>limit:raise RuntimeError('stop')
  time.sleep(.025)
 try:
  with open(n+'.txt','x') as out,open(n+'.err','x') as err,sp.Popen(['./staged'],stdin=sp.PIPE,env=env,stdout=out,stderr=err) as p:
   try:
    limit=time.monotonic()+8
    while 'prepared' not in Path(n+'.err').read_text():
     assert p.poll() is None
     sample(limit)
    limit=time.monotonic()+45
    start=len(ts)
    while len(ts)-start<40 or max(ts[-40:])>67:sample(limit)
    print('panel',len(ts),flush=True)
    with open(n+'.panel','x') as f,open(n+'.display','x') as d,sp.Popen([glob.glob('../122-*/display')[0],'C'],stdout=f,stderr=d) as panel:
     try:
      limit=time.monotonic()+8
      while 'ready' not in Path(n+'.display').read_text():
       assert panel.poll() is None
       sample(limit)
      p.stdin.write(b'G');p.stdin.flush()
      while p.poll() is None or panel.poll() is None:sample(limit)
      assert p.returncode==panel.returncode==0 and len(Path(n+'.txt').read_text().splitlines())==20
     finally:
      if panel.poll() is None:panel.terminate()
   finally:
    if p.poll() is None:p.terminate()
 finally:
  print('samples',ts,flush=True)
  time.sleep(.7)
  check(n+'-after')
