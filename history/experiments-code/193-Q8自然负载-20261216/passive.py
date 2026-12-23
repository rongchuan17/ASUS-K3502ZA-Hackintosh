from observed import *
import struct
lib=ctypes.CDLL(None)
lib.mach_absolute_time.restype=ctypes.c_uint64
def read(key):
 buf=ctypes.create_string_buffer(256);sz=ctypes.c_size_t(256)
 if lib.sysctlbyname(('debug.xepm.'+key).encode(),buf,ctypes.byref(sz),None,0):raise OSError(key)
 return buf.raw[:sz.value]
keys='async_idle async_ccs single_el rcs_single_el async_defers async_ccs_defers async_hw_waits single_el_blocks rcs_single_el_blocks rcs_el1_seen wait_pri_wins'.split()
for name in sys.argv[1:]:
 with open(name+'.jsonl','x') as f:
  for i in range(17):
   t=lib.mach_absolute_time()//1000
   v,n,tj,h,u,pkg,ia,gt=struct.unpack('<4I64xI4x3Q',read('sensors'))
   assert v==1 and 0<h<=tj and 0<u<32
   vals={k:int.from_bytes(read(k),'little') for k in keys}
   row=dict(t=t,h=h,u=u,pkg=pkg,ia=ia,gt=gt,**vals,cost=lib.mach_absolute_time()//1000-t)
   print(json.dumps(row),file=f,flush=True)
   if h>=90:break
   if i<16:time.sleep(.25)
 check(name)
 if h>=90:break
 time.sleep(1)
