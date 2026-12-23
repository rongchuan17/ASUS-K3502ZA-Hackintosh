from window import scan,struct
from pathlib import Path
b=Path(next(Path('..').glob('203-*/live.bin'))).read_bytes()
n=struct.unpack_from('<I',b,12)[0]
for i in range(0,len(b),163872):
 n,h,f=scan(b[i:i+163872],n)
 assert not h and not f
print('negative',len(b)//163872)
for k in range(4094,4101):
 a=bytearray(163872)
 struct.pack_into('<6I',a,0,0x31535742,1,4096,k,40,0)
 for e in (5070,5071):
  for eng in (0,1,2):
   for tail in (0,k):
    struct.pack_into('<IIQIIIIII',a,32+(k-1)%4096*40,k,e,0,eng,0,0,0,0,tail)
    assert scan(a,k-1)[1]==([k] if eng==1 and tail==k else [])
 try:scan(a,k+1)
 except AssertionError:pass
 else:raise AssertionError
print('wrap/filter PASS')
