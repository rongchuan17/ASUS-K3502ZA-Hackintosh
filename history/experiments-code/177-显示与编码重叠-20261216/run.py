from observed import *
def environment(n):
 trial=next(Path('..').glob('173-*/候选/libxedrv.dylib')).resolve()
 original=Path('/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/libxedrv.dylib')
 alt=n=='x'
 assert hashlib.sha256(trial.read_bytes()).hexdigest()=='e61ad1f1ece366e4a4961eaa0f8817e46495e2231062055749a349f787df7dd2'
 assert hashlib.sha256(original.read_bytes()).hexdigest()=='89e6a0e0278c7b544ee760d75ff035d47ffbfb72558976901264cd44f61a882f'
 env=dict(os.environ,XE_EXPECT=str(trial if alt else original))
 if alt:env['DYLD_LIBRARY_PATH']=str(trial.parent)
 return env
clock=ctypes.CDLL(None).mach_absolute_time
clock.restype=ctypes.c_uint64
def cool():
 count=0
 for i in range(140):
  h=temp()
  print(i,h,flush=True)
  count=count+1 if h<=65 else 0
  if count>=5:return
  time.sleep(1)
 raise RuntimeError("warm")
for n in sys.argv[1:]:
 check(n+'-before')
 cool()
 ts=[]
 try:
  with open(n+'.panel','xb') as f,open(n+'.err','xb') as e,sp.Popen(['./front','C'],stdout=f,stderr=e,env=dict(environment(n[0]),ORDER=n[1:])) as p:
   try:
    start=time.monotonic()
    while p.poll() is None:
     ts.append(temp())
     assert ts[-1]<90 and time.monotonic()-start<7
     time.sleep(.02)
    assert p.returncode==0
   finally:
    if p.poll() is None:p.terminate()
 finally:
  print(n,ts,flush=True);time.sleep(.8);check(n+'-after')
