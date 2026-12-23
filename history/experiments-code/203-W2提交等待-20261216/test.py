from activity import *
from tempfile import TemporaryDirectory
with TemporaryDirectory(dir='.') as folder:
 p=Path(folder)/'t'
 v=Path('live.bin').read_bytes()[:163872]
 p.write_bytes(v)
 orig=records(p);assert len(orig)>=4094
 k=sorted(orig)[100]
 pos=32+((k-1)%4096)*40
 p.write_bytes(v+v);assert records(p)==orig
 def reject(b):
  p.write_bytes(b)
  try:records(p)
  except AssertionError:return
  raise ValueError('accepted')
 b=bytearray(v);b[pos+36]^=1
 reject(b)
 p.write_bytes(b+v);assert records(p)==orig
 b=bytearray(v);b[pos+8]^=1
 reject(v+b)
 reject(v[:-1])
 for i in range(6):
  a=(1,i,1,216,2047,2047);b=(100,(i+1)%6,24,2047,216,216)
  assert list(jobs([a,b]))==[(1,100,216)]
  for j in [0,1,2,4,5]:
   z=list(b);z[j]=0 if j==0 else z[j]+1
   assert not list(jobs([a,z]))
print('PASS')
