from cool import *
for n in sys.argv[1:]:
 check(n+'-before')
 count=0
 for i in range(120):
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
  with open(n+'.txt','x') as out,open(n+'.err','x') as err,sp.Popen(['证据/'+('new' if n.startswith('x') else 'base')],stdout=out,stderr=err) as p:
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
