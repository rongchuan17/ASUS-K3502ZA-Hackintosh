from energy import getenergy
from collect import *
import collections,subprocess
def active():
 v=U();size=c.c_size_t(4)
 assert c.CDLL(None).sysctlbyname(b'debug.xepm.async_ccs_defers',c.byref(v),c.byref(size),None,0)==0 and size.value==4
 return v.value
def run(tag):
 out=Path(tag);out.mkdir()
 last=active();start=time.monotonic();prev=0;trigger=None;peak=0;nextq=start;prevq=0
 with (out/'events.bin').open('xb') as f:
  while True:
   t=time.monotonic()
   a=active()
   if trigger is None and (a!=last or t-start>150):
    proc=subprocess.Popen(["./queues","18"],stdout=open(tag+".queues","xb"));trigger=t;print('trigger',t-start,a-last,flush=True)
   if trigger:
    raw=fetch(1);n=epoch(raw)
    if prev:peak=max(peak,n-prev)
    if not prev or n-prev>=300 or t-trigger>=15:
     f.write(raw);prev=n
    if struct.unpack_from('<I',raw,20)[0]:raise RuntimeError('frozen')
   if t>=nextq:
    print("POWER",*getenergy(),flush=True)
    q=blob(fields[0]);ns=struct.unpack_from('<Q',q,len(q)-8)[0]
    if not (out/f'{ns}.bin').exists():
     data=[q]+[blob(n) for n in fields[1:]]
     if blob(fields[0])==q:
      if trigger or not prevq:
       with (out/f'{ns}.bin').open('xb') as o:o.write(b''.join(data))
      prevq=ns
      print(ns,decode3.decode(q)['calls'],a,flush=True)
    nextq=t+.26
   if trigger and t-trigger>=15:break
   time.sleep(.023 if trigger else .055)
 print('peak step',peak)
 time.sleep(1.35);q=blob(fields[0]);ns=struct.unpack_from('<Q',q,len(q)-8)[0]
 data=[q]+[blob(n) for n in fields[1:]]
 if blob(fields[0])==q:(out/f'{ns}.bin').write_bytes(b''.join(data))
 assert proc.wait(timeout=6)==0
run(sys.argv[1])
