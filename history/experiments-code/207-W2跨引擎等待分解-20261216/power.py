import ctypes as c,time,struct
lib=c.CDLL(None)
lib.mach_absolute_time.restype=c.c_uint64
def read(name):
 v=c.create_string_buffer(256);sz=c.c_size_t(256)
 assert not lib.sysctlbyname(('debug.xepm.'+name).encode(),v,c.byref(sz),None,0)
 return v.raw[:sz.value]
for i in range(5):
 if i:time.sleep(1)
 t=lib.mach_absolute_time()/1e9
 version,n,tj,h,u,pkg,ia,gt=struct.unpack('<4I64xI4x3Q',read('sensors'))
 assert version==1 and 0<h<=tj and 0<u<32
 vals=[pkg,ia,gt]
 print(t,h,int.from_bytes(read('gt_cur_floor_mhz'),'little'),int.from_bytes(read('async_ccs_defers'),'little'),vals,([round(((j-k)%2**32)/(2**u)/(t-prev),2) for j,k in zip(vals,last)] if i else []))
 prev=t;last=vals
