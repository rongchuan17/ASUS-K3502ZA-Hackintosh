from reader import *
from pathlib import Path
import decode3,sys
match=fn(io,'IOServiceMatching',P,c.c_char_p)
service=fn(io,'IOServiceGetMatchingService',U,U,P)(0,match(b'IntelAccelerator'))
if not service:raise RuntimeError('service unavailable')
fields=['q3-trace','q4-trace','q5-trace','q6-trace','q7-push','q7-display','q8-rcs']
names={n:string(None,('xe-'+n).encode(),0x08000100) for n in fields}
def blob(n):
 obj=get(service,names[n],None,0)
 if not obj:raise RuntimeError(n)
 try:
  assert kind(obj)==dataType
  return c.string_at(ptr(obj),length(obj))
 finally:release(obj)
def watch(out,seconds):
 start=time.monotonic();last=0;prev=None;steps=0;saved=0
 while time.monotonic()-start<seconds:
  q=blob(fields[0])
  ns=struct.unpack_from('<Q',q,len(q)-8)[0]
  if ns!=last:
   phase=decode3.decode(q)
   calls=phase['calls'][1]
   print(ns,calls,phase['count'],flush=True)
   if prev==None or calls!=prev:
    data=[q]+[blob(n) for n in fields[1:]]
    if blob(fields[0])!=q:continue
    out.mkdir(exist_ok=True)
    with (out/(str(ns)+'.bin')).open('xb') as f:f.write(b''.join(data))
    saved+=1
   last=ns;prev=calls;steps+=1
  time.sleep(.25)
 print('steps',steps,'saved',saved)
if __name__=='__main__':watch(Path(sys.argv[1]),int(sys.argv[2]))
