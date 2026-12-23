"""Offline byte verification only; never invokes native code or RTC I/O."""
from pathlib import Path
import hashlib,json,struct
p=Path(__file__).resolve().parent
src=p.parent/'capture-channel-audit/late-stage-20261031/AppleRTC-KC-view.macho'
b=src.read_bytes();assert struct.unpack_from('<I',b)[0]==0xfeedfacf
n=struct.unpack_from('<I',b,16)[0];off=32;segs=[]
for _ in range(n):
 cmd,size=struct.unpack_from('<II',b,off)
 if cmd==0x19:
  vm,vs,fo,fs=struct.unpack_from('<QQQQ',b,off+24);segs.append((vm,vs,fo,fs))
 off+=size
def read(a,n):
 for vm,vs,fo,fs in segs:
  if vm<=a and a+n<=vm+fs:return b[fo+a-vm:fo+a-vm+n]
 raise ValueError(hex(a))
checks=[]
def verify(a,h):
 assert read(a,len(bytes.fromhex(h))).hex()==h
 checks.append({'address':hex(a),'bytes':h})
# 1F is recorded before the caller tests whether to program a wake alarm.
verify(0xffffff8001c23865,'b91f000000')
verify(0xffffff8001c2386a,'e83bd6ffff')
verify(0xffffff8001c2386f,'80bbb300000001')
verify(0xffffff8001c238d2,'e8ddf3ffff')
# Hour/minute/second/day readback mismatches return to the same retry path.
for a,h in [(0xffffff8001c22fa3,'0f851affffff'),(0xffffff8001c22fb9,'0f8504ffffff'),(0xffffff8001c22fcf,'0f85eefeffff'),(0xffffff8001c22fed,'0f85d0feffff')]:
 verify(a,h);assert a+6+int.from_bytes(read(a+2,4),'little',signed=True)==0xffffff8001c22ec3
verify(0xffffff8001c22ebd,'0f843f010000') # month match exits; mismatch falls through to retry
verify(0xffffff8001c22ef3,'bfe8030000') # retry sleep argument1000; not a retry bound
verify(0xffffff8001c23177,'41ffc6')
verify(0xffffff8001c2317a,'4183fe64')
verify(0xffffff8001c2317e,'758b') # separate AIE loop limited100, not readback loop
# Current-time UIP polling has independent backward paths, without explicit iteration bound.
verify(0xffffff8001c2264f,'0f8888000000')
verify(0xffffff8001c226d5,'0f8865ffffff')
verify(0xffffff8001c22702,'e927ffffff')
# Different wake and power-on calendar records.
verify(0xffffff8001c22044,'4d8da720010000')
verify(0xffffff8001c2209b,'4d8da738010000')
result={'byte_checks':checks,'view_sha256':hashlib.sha256(b).hexdigest(),'readback_retry_has_explicit_iteration_cap':False,'AIE_enable_retry_has_separate_100_limit':True,'actual_failure_path_executed':False,'hardware_writes':[],'power_actions':[]}
(p/'byte-verification.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({'checks':len(checks),'readback_limit':False,'AIE_limit':100,'actual_fault_proven':False}))
