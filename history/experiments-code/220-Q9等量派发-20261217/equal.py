"""Short, independent Metal commands. No settings, EFI or installed library changes."""
from pathlib import Path
import select,time,struct,subprocess as sp,sys,json
import energy,audit,q9,reader,collect,fast
def sample(label,active=True):
 t,t2,h,u,pkg,ia,gt,mhz,defer=energy.getenergy()
 print(label,t,h,mhz,defer,flush=True)
 if active and h>=90:raise RuntimeError('thermal stop')
 return h
def cool(target=None):
 recent=[]
 for _ in range(360):
  recent.append(sample('cool',False))
  if len(recent)>=21 and max(recent[-21:])<=75 and sum(recent[-21:])<=68*21 and max(recent[-5:])<=65:
   if target is None or energy.getenergy()[7]==target:return
  time.sleep(.25)
 raise RuntimeError('cooling window not met')
def expect(p,tag):
 t=time.monotonic()
 while time.monotonic()-t<8:
  sample(tag)
  if select.select([p.stdout],[],[],.005)[0]:
   line=p.stdout.readline()
   if not line:raise RuntimeError((tag,p.poll()))
   return line
 raise TimeoutError(tag)
def capture(s):
 a,b=q9.read(),q9.read()
 e=reader.fetch(1)
 Path(s+'.q9').write_bytes(a+b)
 Path(s+'.csb').write_bytes(e)
 _,frozen,hits=fast.scan(e)
 if frozen or hits or q9.header(b)[1] or struct.unpack_from('<Q',collect.blob('q4-trace'))[0]:raise RuntimeError('frozen, corrected, lost or fault')
 return reader.epoch(e),q9.header(a)[0],q9.header(b)[0]
def run(out):
 cool()
 with open(out/'times','xb') as text,open(out/'metal','xb') as err,sp.Popen(['./paired','1536'],stdin=sp.PIPE,stdout=sp.PIPE,stderr=err) as p:
  try:
   assert expect(p,'startup')==b'ready\n'
   for i in range(-1,12):
    stem=str(out/f'b{i}')
    print('batch',i,flush=True)
    if i<=0 or i%2==0:target=None
    for attempt in range(3):
     cool(target)
     l,x,y=capture(stem+'a')
     probe=energy.getenergy()
     if probe[2]>68:raise RuntimeError('rebound')
     if (target is None or probe[7]==target) and probe[7] in (1050,1500):
      target=probe[7]
      print('start',probe[0],probe[2],probe[7],probe[8],flush=True)
      break
     print('moved',probe[0],probe[2],probe[7],flush=True)
    else:raise RuntimeError('floor changed during capture')
    p.stdin.write(b'g');p.stdin.flush()
    line=expect(p,'running');text.write(line);text.flush()
    h,z,w=capture(stem+'b')
    assert int(line.split()[0])==i and 0<h-l<4096 and x<=y<z<=w and w-x<8192
    for _ in range(12):time.sleep(.025);sample('post')
    time.sleep(.9)
    audit.snap(stem+'.json')
   assert p.wait(timeout=4)==0
   print('success',flush=True)
  finally:
   if p.poll() is None:p.terminate()
   p.wait(timeout=4)
audit.check('trial/after.json')
o=Path(sys.argv[1]);o.mkdir()
audit.snap(o/'before.json')
try:run(o)
finally:
 time.sleep(1.3)
 audit.snap(o/'after.json')
