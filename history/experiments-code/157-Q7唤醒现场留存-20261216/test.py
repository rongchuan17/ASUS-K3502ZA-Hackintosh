from incident import *
import random
random.seed(157)
def sample(n):
 b=bytearray(163872);struct.pack_into('<8I',b,0,0x31535742,1,4096,n,40,0,MASK,0)
 for x in range(n-4095,n+1):
  i=x&MASK
  struct.pack_into('<IIQIIIIII',b,32+40*((i-1)%4096),i,4511,10**14+x,0,0x18098,7,2000,2000,i)
 return b
for n in [0,1,4095,4096,MASK,65536]+[random.randrange(1<<32) for i in range(64)]:
 b=sample(n)
 accepted=set(x[0] for x in records(b))
 assert accepted=={i&MASK for i in range(n-4095,n+1)}-{0}
 i=random.choice(sorted(accepted));off=32+40*((i-1)%4096)
 for j in [0,36]:
  v=b.copy();struct.pack_into('<I',v,off+j,0)
  assert {r[0] for r in records(v)}==accepted-{i}
 v=b.copy()
 for j in [0,36]:struct.pack_into('<I',v,off+j,(i-4096)&MASK)
 assert {r[0] for r in records(v)}==accepted-{i}
print('70 windows, 210 overwrite or torn record cases passed')
import tempfile
with tempfile.TemporaryDirectory(dir='.') as tmp:
 p=Path(tmp)/'a';q=Path(tmp)/'b'
 p.write_bytes(sample(5000));q.write_bytes(sample(5200))
 z,g=merge([q,p,q]);assert len(z)==4296 and not g
 q.write_bytes(sample(9200))
 z,g=merge([p,q]);assert len(z)==8192 and g[0][0]==104
 b=sample(5200);struct.pack_into('<I',b,32+40*((5000-1)%4096)+20,10);q.write_bytes(b)
 try:merge([p,q])
 except ValueError:pass
 else:raise AssertionError('different payload')
print('overlap, dropped range and conflict PASS')
assert list(records(Path('probe1.bin').read_bytes()))!=[]
