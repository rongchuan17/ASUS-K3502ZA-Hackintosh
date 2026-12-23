from b6 import *
from pathlib import Path
b=Path('fixture.bin').read_bytes()
row,=decode(b)
assert row['status']=='nativeReturned' and row['before']==100 and row['after']==101
def changed(i,v):
 a=bytearray(b);struct.pack_into('<I',a,i,v);return a
def bad(a):
 try:decode(a)
 except ValueError:return
 raise AssertionError()
for j in range(len(b)):bad(b[:j])
for a,v in [(0,1),(4,2),(8,12),(12,9),(40,0),(44,6),(52,6),(72,37),(84,2),(88,2),(92,2),(96,0),(96,7),(100,2)]:bad(changed(a,v))
assert decode(changed(100,0))==[dict(index=1,status='pending')]
for i in (0,1):
 r=decode(changed(84,i))[0];assert r['after']==None and bool(r['before'])==bool(i)
print('720 truncations, 14 invalid fields, pending and partial reads PASS')
