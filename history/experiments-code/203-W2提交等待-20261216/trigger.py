"""Capture rolling CSB records around natural compute activity only."""
from observed import *
from reader import fetch
import struct,collections
def active():
 v=ctypes.c_uint();size=ctypes.c_size_t(4)
 assert ctypes.CDLL(None).sysctlbyname(b'debug.xepm.async_ccs_defers',ctypes.byref(v),ctypes.byref(size),None,0)==0 and size.value==4
 return v.value
def watch(n,seconds):
 check(n+'before')
 last=active()
 start=time.monotonic()
 while time.monotonic()-start<seconds:
  time.sleep(.05)
  curr=active()
  if curr==last:continue
  print('ccs trigger',curr-last,flush=True)
  with open(n+'.bin','xb') as f:
   for i in range(28):
    b=fetch(1)
    f.write(b)
    if struct.unpack_from('<I',b,20)[0]:break
    time.sleep(.05)
  break
 check(n+'after')
if __name__=='__main__':watch(sys.argv[1],int(sys.argv[2]))
