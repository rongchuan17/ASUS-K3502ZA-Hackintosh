import struct
from pathlib import Path
for pattern,count in [('52-*/证据',99),('58-*/现场',109)]:
 p=next(Path('..').glob(pattern))
 b=(p/'trace.bin').read_bytes()
 h=struct.unpack_from('<8I',b)
 assert h[:3]==(0x31535742,1,4096) and h[4:7]==(40,1,33)
 a=[]
 for i in range(h[3]-4095,h[3]+1):
  r=struct.unpack_from('<IIQ6I',b,32+(i-1)%4096*40)
  assert r[0]==r[-1]==i
  if r[3]==2:a.append(r)
 idx=[i for i,x in enumerate(a) if x[1]==2086]
 assert len(idx)==count
 for i,j in zip(idx,idx[1:]+[len(a)]):
  def rows(k):return [x[4:7] for x in a[i:j] if x[1]==k]
  u,v=rows(5070)
  _,s=rows(3072)
  _,d=rows(5071)
  assert (u[0]+1)%6==v[0] and s[1]==u[1]>>15 and d[0]==v[0] and (d[2]>>5)&2047==v[2]>>15
  assert d[1]==(2184 if v[1]&4 else 24)
  print(*u,*v,*s,*d)
