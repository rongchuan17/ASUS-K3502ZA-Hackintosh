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
def trial(n,order):
 assert sorted(order)==list('bbiixx')
 check(n+'-before')
 cool()
 ts=[];ps={}
 def wait(t):
  while True:
   now=clock()
   ts.append((now,temp()))
   if ts[-1][1]>=90:raise RuntimeError('heat')
   if now>=t:return
   time.sleep(min(.019,(t-now)/1e9))
 try:
  with contextlib.ExitStack() as files:
   def output(s):return files.enter_context(open(n+s,'xb'))
   for v in 'bx':
    ps[v]=sp.Popen(['./worker'],stdin=sp.PIPE,stdout=output(v+'.txt'),stderr=output(v+'.err'),env=environment(v))
    end=clock()+4000000000
    while not Path(n+v+'.txt').read_bytes().startswith(b'ready'):
     assert ps[v].poll() is None and clock()<end
     wait(clock()+16000000)
   cool()
   ps['p']=sp.Popen(['./panel','C'],stdout=output('.panel'),stderr=output('.display'))
   end=clock()+1100000000
   while b'ready' not in Path(n+'.display').read_bytes():
    assert ps['p'].poll() is None and clock()<end
    wait(clock()+8000000)
   start=clock()+80000000
   Path(n+'.plan').write_text(f'{start} {order}\n')
   for i,v in enumerate(order):
    for j in range(7):
     wait(start+560000000*i+70000000*j)
     assert ps['p'].poll() is None
     if v!='i':
      ps[v].stdin.write(b'A');ps[v].stdin.flush()
   end=clock()+2200000000
   while any(p.poll() is None for p in ps.values()):
    assert clock()<end
    wait(clock()+18000000)
   assert all(p.returncode==0 for p in ps.values())
 finally:
  for p in ps.values():
   if p.poll() is None:p.terminate()
   p.wait(timeout=3)
  Path(n+'.temp').write_text(json.dumps(ts))
  print(n,max(t[1] for t in ts),flush=True)
  time.sleep(.7);check(n+'-after')
for arg in sys.argv[1:]:trial(*arg.split('-'))
