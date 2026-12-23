from pathlib import Path
import importlib.util,struct
r=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('decoder',r/'decode-batch.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
def fixture(status=0,committed=True,count=12,copied=48,stable=1):
 header=struct.pack('<8I',0x38424342,1,1,1,344,64,0,0)
 payload=[0x50800008,0x03000100,0,0x100010,0x12340000,0,0,0x100,0x56780000,0,0x05000000,0]+[0]*52
 record=struct.pack('<IIQ4IQ8IQII64I',1,status,100,3,32,6,0,0x41588000,count,copied,0xc0,0xc0,1,1,1,stable,110,1 if committed else 0,0,*payload)
 return header+record
valid=m.decode(fixture())['records'][0]
assert valid['full_payload'] and valid['packets'][0]['name']=='XY_FAST_COPY_BLT'
assert valid['packets'][0]['source_address_raw']=='0x56780000'
for args in [dict(status=6,copied=24),dict(committed=False),dict(stable=0),dict(count=0,copied=0),dict(status=7)]:
 rec=m.decode(fixture(**args))['records'][0];assert not rec['usable_prefix'] and not rec['packets']
assert m.packets([0x50800008])[0]['status']=='truncated-packet'
assert m.packets([0xffffffff])[0]['status']=='unknown-header-stop'
assert m.packets([0x54f00008]+[0]*9+[0x05000000,0])[0]['name']=='XY_SRC_COPY_BLT'
for data in [b'',fixture()[:-1],b'BAD!'+fixture()[4:]]:
 try:m.decode(data)
 except ValueError:pass
 else:raise AssertionError('bad ABI accepted')
(r/'synthetic-batch.bin').write_bytes(fixture())
print('decoder: ABI, source/fast opcodes, addresses, packet truncation, partial/uncommitted/unstable rejection: PASS')
