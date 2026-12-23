from observed import *
import struct
lib=ctypes.CDLL(None);clock=lib.mach_absolute_time;clock.restype=ctypes.c_uint64
name=sys.argv[1]
with open(name+'.jsonl','x') as f,sp.Popen(['./limits','pmtelemetry_cpu','26'],stdout=sp.PIPE) as p:
 try:
  for line in p.stdout:
   row=json.loads(line)
   buf=ctypes.create_string_buffer(112);size=ctypes.c_size_t(len(buf))
   row['sensorStart']=clock()
   assert not lib.sysctlbyname(b'debug.xepm.sensors',buf,ctypes.byref(size),None,0) and size.value==112
   row['sensorEnd']=clock()
   row['temperature']=struct.unpack_from('<I',buf.raw,12)[0]
   row['unit'],row['pkg'],row['ia'],row['gt']=struct.unpack_from('<I4x3Q',buf.raw,80)
   for key in ('gt_cur_floor_mhz','gt_busy_pct'):
    val=ctypes.c_uint();sz=ctypes.c_size_t(4)
    assert not lib.sysctlbyname(('debug.xepm.'+key).encode(),ctypes.byref(val),ctypes.byref(sz),None,0)
    row[key]=val.value
   print(json.dumps(row),file=f,flush=True)
 finally:
  if p.poll() is None and not p.stdout.closed:p.wait(timeout=4)
assert p.returncode==0
