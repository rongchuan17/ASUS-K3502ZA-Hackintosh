from observed import *
for n in sys.argv[1:]:
 trial=Path('候选/libxedrv.dylib').resolve()
 original=Path('/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/libxedrv.dylib')
 alt=n.startswith('x')
 assert hashlib.sha256(trial.read_bytes()).hexdigest()=='e9556cffba272649e90fed4c46f806e4d452ec4e8a037ab5d70a4e7d95397598'
 assert hashlib.sha256(original.read_bytes()).hexdigest()=='89e6a0e0278c7b544ee760d75ff035d47ffbfb72558976901264cd44f61a882f'
 env=dict(os.environ,XE_EXPECT=str(trial if alt else original))
 if alt:env['DYLD_LIBRARY_PATH']=str(trial.parent)
 check(n+'-before')
 count=0
 for i in range(180):
  heat=temp()
  p=sp.check_output(['ps','-A','-o','pcpu=,comm='],text=True) if heat<=65 else ""
  load=sum(float(x.split()[0]) for x in p.splitlines() if x.endswith('MTLCompilerService'))
  print(n,i,heat,load,flush=True)
  count=count+1 if heat<=65 and load<10 else 0
  if count>=5:break
  time.sleep(1)
 else:raise RuntimeError('background')
 ts=[]
 try:
  with open(n+'.panel','x') as f,open(n+'.display','x') as d,sp.Popen(['./handoff','C'],stdout=f,stderr=d) as panel:
   try:
    start=time.monotonic()
    def sample():
     ts.append(temp())
     if ts[-1]>=90 or time.monotonic()-start>8:raise RuntimeError('stop')
     time.sleep(.025)
    while "ready" not in Path(n+'.display').read_text():
     assert panel.poll() is None
     sample()
    with open(n+'.txt','x') as out, open(n+'.err','x') as err,sp.Popen(['./visible'],env=env,stdout=out,stderr=err) as p:
     try:
      while p.poll() is None:sample()
      assert not p.returncode and len(Path(n+'.txt').read_text().splitlines())==20,p.returncode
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

