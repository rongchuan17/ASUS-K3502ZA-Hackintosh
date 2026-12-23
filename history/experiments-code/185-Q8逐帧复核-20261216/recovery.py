from pathlib import Path
import struct
base=next(Path('..').glob('183-*'))
b=(base/'wait-map-v1.bin').read_bytes()
assert struct.unpack_from('<4I',b)==(0x31504d57,1,2352,4)
reset=struct.unpack_from('<QQ',(base/'gpu-reset-v1.bin').read_bytes(),72)
ui=(base/'ui-timeout-v1.bin').read_bytes()
for i in range(4):
 p=16+i*2352
 seq,ch,ep,tid=struct.unpack_from('<4I',b,p)
 last,result,end,_=struct.unpack_from('<4I',b,p+2336)
 assert seq==end==tid==i+1 and ep==last
 for delta,off in [(16,8),(1176,88)]:
  t=struct.unpack_from('<Q',b,p+delta)[0]
  assert t==struct.unpack_from('<Q',ui,32+i*352+off)[0]
  a=list(struct.iter_unpack('<8I',b[p+delta+8:p+delta+1160]))
  assert all(a[k][0]&3==3 for k in (10,29,32))
  print(i+1,ch,round((t-reset[0])/1e6,3),*[a[k][1:4] for k in (10,29,32)])
