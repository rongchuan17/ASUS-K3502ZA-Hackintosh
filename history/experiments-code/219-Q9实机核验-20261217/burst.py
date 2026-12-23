import q9,guard,health,contextlib
from collect import *
from energy import getenergy
import subprocess
tag=sys.argv[1]
out=Path(tag);out.mkdir()
def check(s):
 name=tag+'-'+s+'.json'
 with open(name,'x') as f,contextlib.redirect_stdout(f):
  rc=guard.main('bcs5-ctx2-q5-slot3-gt1-q6-q7-w1-q8-w2-q9')
 assert not rc
 return health.check(name)
def snaps(t,q):
 ns=struct.unpack_from('<Q',q,len(q)-8)[0]
 path=out/f'{ns}.bin'
 if path.exists():return
 buffers=[q]+[blob(n) for n in fields[1:]]
 if q==blob(fields[0]):path.write_bytes(b''.join(buffers))
def run():
 start=time.monotonic()
 prev=blob(fields[0])
 base=decode3.decode(prev)
 peak=0
 while time.monotonic()-start<175:
  time.sleep(.25)
  raw=blob(fields[0])
  if raw==prev:continue
  v=decode3.decode(raw)
  delta=v['calls'][1]-base['calls'][1]
  assert delta>=0
  peak=max(peak,delta)
  if delta:print('ccs',v['snapshot_ns'],delta,flush=True)
  if delta>=3 or (any(r[3]=='ccs' and r[1]>=2000 and r[0]*1000>base['snapshot_ns'] for r in v['events'])):break
  base=v;prev=raw
 else:
  print('no burst, max delta',peak);return
 print('trigger',time.monotonic()-start,flush=True)
 t=time.monotonic();np=nq=last=0
 with (out/'events.bin').open('xb') as f,(out/'q9.bin').open('xb') as o,open(tag+'.queues','xb') as g,subprocess.Popen(['./queues','22'],stdin=subprocess.PIPE,stdout=g) as p:
  try:
   p.stdin.write(b'f');p.stdin.flush()
   while time.monotonic()-t<14:
    now=time.monotonic()
    b=fetch(1);i=epoch(b)
    if not last or i-last>=480:f.write(b);last=i
    if struct.unpack_from('<I',b,20)[0]:raise ValueError('frozen')
    if now>=np:
     o.write(q9.read()+q9.read());np=now+.17
    if now>=nq:
     snaps(now,blob(fields[0]));nq=now+.26
     print('POWER',*getenergy(),flush=True)
    time.sleep(.019)
   f.write(fetch(1));o.write(q9.read()+q9.read())
  finally:p.stdin.close();p.wait(timeout=5)
 time.sleep(1.15);snaps(0,blob(fields[0]))
check('before')
try:run()
finally:check('after')
