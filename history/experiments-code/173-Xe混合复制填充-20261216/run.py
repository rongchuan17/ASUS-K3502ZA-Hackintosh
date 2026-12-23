from observed import *
for n in sys.argv[1:]:
 trial=Path('候选/libxedrv.dylib').resolve()
 original=Path('/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/libxedrv.dylib')
 alt=n.startswith('x')
 assert hashlib.sha256(trial.read_bytes()).hexdigest()=='e61ad1f1ece366e4a4961eaa0f8817e46495e2231062055749a349f787df7dd2'
 assert hashlib.sha256(original.read_bytes()).hexdigest()=='89e6a0e0278c7b544ee760d75ff035d47ffbfb72558976901264cd44f61a882f'
 env=dict(os.environ,XE_EXPECT=str(trial if alt else original))
 if alt:env['DYLD_LIBRARY_PATH']=str(trial.parent)
 check(n+'-before')
 count=0
 for i in range(90):
  p=sp.check_output(['ps','-A','-o','pcpu=,comm='],text=True)
  load=sum(float(x.split()[0]) for x in p.splitlines() if x.endswith('MTLCompilerService'))
  heat=temp()
  print(n,i,heat,load,flush=True)
  count=count+1 if heat<=65 and load<10 else 0
  if count>=5:break
  time.sleep(1)
 else:raise RuntimeError('background')
 ts=[]
 try:
  with open(n+'.txt','x') as out,open(n+'.err','x') as err,sp.Popen(['./probe'],env=env,stdout=out,stderr=err) as p:
   start=time.monotonic()
   while p.poll() is None:
    ts.append(temp())
    if ts[-1]>=90 or time.monotonic()-start>8:
     p.terminate();raise RuntimeError('stop')
    time.sleep(.025)
   assert not p.returncode and len(Path(n+'.txt').read_text().splitlines())==20,p.returncode
 finally:
  print(n,'samples',ts,flush=True)
  time.sleep(.9)
  check(n+'-after')
