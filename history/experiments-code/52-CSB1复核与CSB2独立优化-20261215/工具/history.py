from pathlib import Path
import struct,hashlib
root=Path(__file__).resolve().parents[1]
with (root/'证据/history.tsv').open('w') as f:
 for p in sorted(root.parent.glob('4[0138]-*/证据/**/trace.bin')):
  raw=p.read_bytes();h=struct.unpack_from('<8I',raw)
  assert h[:3]==(0x31535742,1,4096) and h[4]==40
  events=[struct.unpack_from('<IIQ6I',raw,32+(j-1)%4096*40) for j in range(h[3]-4095,h[3]+1)]
  assert all(a[0]==a[-1]==j for j,a in enumerate(events,h[3]-4095))
  for eng in (0,2):
   a=[v for v in events if v[1]==5070 and v[3]==eng]
   pairs=[(u,z) for u,z in zip(a,a[1:]) if u[6]>>15==2047 and z[5]>>15==2047 and (u[4]+1)%6==z[4]]
   bad=[(u,z) for u,z in pairs if u[5]>>15!=z[6]>>15]
   print(p.relative_to(root.parent),hashlib.sha256(raw).hexdigest()[:12],eng,len(pairs),'mismatches',len(bad),bad[:1])
   for u,z in pairs:print(eng,z[4],u[5],u[6],z[5],z[6],file=f)
