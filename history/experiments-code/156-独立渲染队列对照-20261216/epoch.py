from observed import *
import struct,guard
raw,=re.findall('"asus-wake-epoch-v1" = <([0-9a-fA-F]+)>',guard.read('/usr/sbin/ioreg','-lw0'))
buf=bytes.fromhex(raw)
print(len(buf),struct.unpack_from('<12I',buf))
assert struct.unpack_from('<3I',buf)==(0x50454b57,3,16)
for i in range(16):
 pos=len(buf)-4096+i*256
 r=struct.unpack_from('<IIQQIII',buf,pos)
 if r[0]:print(i,r,struct.unpack_from('<I',buf,pos+252))
with open('epochs.bin','xb') as f:f.write(buf)
