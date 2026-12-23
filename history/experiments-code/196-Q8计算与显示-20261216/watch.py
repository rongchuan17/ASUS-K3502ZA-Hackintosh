from observed import *
def count():
 x=ctypes.c_uint();size=ctypes.c_size_t(4)
 assert ctypes.CDLL(None).sysctlbyname(b'debug.xepm.async_ccs_defers',ctypes.byref(x),ctypes.byref(size),None,0)==0 and size.value==4
 return x.value
check('start')
last=count();n=0;start=time.monotonic()
while time.monotonic()-start<120 and n<6:
 time.sleep(.5)
 cur=count()
 if cur!=last:
  print('trigger',time.monotonic()-start,cur-last,flush=True)
  check('burst'+str(n));n+=1;last=cur
check('end')
