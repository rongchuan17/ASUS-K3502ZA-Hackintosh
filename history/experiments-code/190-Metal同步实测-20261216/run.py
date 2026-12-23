from observed import *
def run(n,exe='dual'):
 x=n.startswith('x')
 lib=next(Path('..').glob('189-*/候选/libv9mtlinitfix.dylib')).resolve() if x else Path('/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib')
 assert hashlib.sha256(lib.read_bytes()).hexdigest()==('09d564f9d9e273c3504941dad607fe9833d3f9fb4765585ba32fbeea45c77a69' if x else '302ef075308cc63baf90ccba32956bf587fef29905b35f7a39decdd99e97560c')
 env=dict(os.environ,V9MTL_INITFIX_LOG='1',V9MTL_STATS_PATH=str(lib),OUTFILE=str(Path(n+'.bin').resolve()))
 if x:env['DYLD_LIBRARY_PATH']=str(lib.parent)
 check(n+'-before')
 cool=0
 for i in range(140):
  h=temp();print(i,h,flush=True)
  cool=cool+1 if h<=65 else 0
  if cool>=5:break
  time.sleep(1)
 else:raise RuntimeError("warm")
 ts=[]
 try:
  with open(n+'.log','xb') as f,sp.Popen(['./'+exe,'8','256'],env=env,stdout=f,stderr=sp.STDOUT) as p:
   try:
    start=time.monotonic()
    while p.poll() is None:
     ts.append(temp())
     if ts[-1]>=90 or time.monotonic()-start>=8:raise RuntimeError('stop')
     time.sleep(.02)
    print('exit',p.returncode,flush=True)
    assert p.returncode==0
    o=Path(n+'.log').read_text()
    assert re.findall(r'v9mtlinitfix (v[0-9.]+):.*installed hooks',o)==['v4.35' if x else 'v4.34']
   finally:
    if p.poll() is None:p.terminate()
 finally:
  print(n,ts,flush=True);time.sleep(.8);check(n+'-after')
if __name__=='__main__':
 for n in sys.argv[1:]:run(n)
