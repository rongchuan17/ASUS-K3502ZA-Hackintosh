from retain import *
from bcs import waits
for p in [*Path('.').glob('a*.bin'),next(Path('..').glob('204-*/paired.bin'))]:
 raw=p.read_bytes()
 for o in range(0,len(raw),163872):
  assert scan(raw[o:o+163872])[1:]==(0,{})
for k in [1,4095,4096,4097,8192,8193]:
 for idx in range(4):
  for tail in [0,k]:
   for age in [0,100,4095,4096]:
    b=bytearray(163872)
    struct.pack_into('<6I',b,0,0x31535742,1,4096,k+age,40,0)
    struct.pack_into('<IIQIIIIII',b,32+40*((k-1)%4096),k,5080+idx,0,2,1,3,3,3,tail)
    assert list(scan(b)[2])==([k] if tail and age<4096 else [])
for i in range(6):
 r=[(10,i,1,6,2047,2047),(20,(i+1)%6,2184,2047,6,6),(50,(i+2)%6,1,6,2047,2047),(54,(i+3)%6,24,2047,6,6)]
 assert list(waits(r))==[(20,50,54,6)]
 for j in range(4):assert not list(waits(r[:j]+r[j+1:]))
 for j in [0,1,2,4,5]:
  a=list(r);b=list(a[1]);b[j]=999;a[1]=tuple(b);assert not list(waits(a))
print('trigger filters 192, wait cases 60 and real negative buffers PASS')
