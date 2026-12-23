from pathlib import Path
from cross33 import decode
import struct,subprocess as sp,tempfile
root=Path(__file__).resolve().parents[1]
def reject(b):
 try:decode(b)
 except ValueError:return
 raise AssertionError()
b=bytearray(2832)
struct.pack_into('<8I',b,0,0x33574358,1,176,1,1,33,1,1)
struct.pack_into('<4I',b,176,1,1,1,0)
for t in [32,104]:
 struct.pack_into('<Q',b,t,t)
 struct.pack_into('<8I',b,t+40,15,7853,7852,1,0,19,50,49)
x=decode(b)[0];assert x['before']['lanes'][33]['state']=='not_reached'
reject(b[:-1]);reject(next(root.parent.glob('52-*/证据/cross.bin')).read_bytes())
for off,val in [(184,0),(20,32),(4,2),(84,2)]:
 c=bytearray(b);struct.pack_into('<I',c,off,val);reject(c)
with tempfile.TemporaryDirectory() as t:
 sp.run(['clang','-O2',root/'工具/cross33.c','-framework','CoreFoundation','-framework','IOKit','-o',Path(t)/'reader'],check=True)
print('ch33 reader builds, synthetic 33->19 valid and 6 invalid records rejected')
