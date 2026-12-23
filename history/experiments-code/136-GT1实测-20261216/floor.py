import time,ctypes,collections
lib=ctypes.CDLL(None)
def read(k):
 a=ctypes.c_uint();z=ctypes.c_size_t(4)
 assert not lib.sysctlbyname(('debug.xepm.'+k).encode(),ctypes.byref(a),ctypes.byref(z),None,0)
 return a.value
for i in range(1250):
 print(time.monotonic_ns(),read('gt_cur_floor_mhz'),read('gt_busy_pct'))
 time.sleep(.02)
