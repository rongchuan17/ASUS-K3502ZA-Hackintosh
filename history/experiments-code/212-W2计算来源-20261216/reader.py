import ctypes as c,struct,time
P=c.c_void_p;U=c.c_uint;L=c.c_long
io=c.CDLL('/System/Library/Frameworks/IOKit.framework/IOKit')
cf=c.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
def fn(lib,name,ret,*args):
 f=getattr(lib,name);f.argtypes=args;f.restype=ret;return f
root=fn(io,'IORegistryGetRootEntry',U,U)(0)
assert root
get=fn(io,'IORegistryEntryCreateCFProperty',P,U,P,P,U)
release=fn(cf,'CFRelease',None,P)
kind=fn(cf,'CFGetTypeID',L,P)
dataType=fn(cf,'CFDataGetTypeID',L)()
length=fn(cf,'CFDataGetLength',L,P)
ptr=fn(cf,'CFDataGetBytePtr',P,P)
string=fn(cf,'CFStringCreateWithCString',P,P,c.c_char_p,U)
keys=[string(None,k,0x08000100) for k in [b'asus-wake-epoch-v1',b'asus-bcs-wake-source-v1',b'asus-bcs-wake-source-build']]
def fetch(i):
 obj=get(root,keys[i],None,0)
 if not obj:raise ValueError('unavailable property '+str(i))
 try:
  assert kind(obj)==dataType and length(obj)==[4456,163872][i]
  b=c.string_at(ptr(obj),length(obj))
  assert struct.unpack_from('<3I',b)==[(0x50454b57,3,16),(0x31535742,1,4096)][i]
  return b
 finally:release(obj)
def epoch(buf):return struct.unpack_from('<I',buf,12)[0]
if __name__=='__main__':
 from pathlib import Path
 import sys
 for i in [0,1]:
  t=time.monotonic_ns();b=fetch(i)
  print(i,len(b),epoch(b),(time.monotonic_ns()-t)/1e3)
  with open(sys.argv[1]+str(i)+'.bin','xb') as f:f.write(b)
