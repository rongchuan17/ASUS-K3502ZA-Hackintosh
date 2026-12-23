from pathlib import Path
import struct,collections
w=Path(__file__).resolve().parents[2]
cases=[]
for p in sorted(w.glob('4[0138]-*/证据/**/trace.bin'))+[next(w.glob('52-*/证据/trace.bin')),next(w.glob('55-*/现场/trace.bin'))]:
 data=p.read_bytes()
 h=struct.unpack_from('<8I',data);assert h[:3]==(0x31535742,1,4096) and h[4]==40
 a=[struct.unpack_from('<IIQ6I',data,32+(i-1)%4096*40) for i in range(h[3]-4095,h[3]+1)]
 assert all(v[0]==v[-1]==i for i,v in enumerate(a,h[3]-4095))
 print(str(p.relative_to(w)), 'timeout_ch',h[6],'patched1078',sum(v[1]==1078 for v in a))
 for engine in [0,1,2]:
  x=[v for v in a if v[1]==5070 and v[3]==engine]
  if not x:continue
  pairs=[(u,v) for u,v in zip(x,x[1:]) if (u[4]+1)%6==v[4] and u[6]>>15==2047 and v[5]>>15==2047]
  print('mismatches',[(u[4],u[5]>>15,v[6]>>15) for u,v in pairs if u[5]>>15!=v[6]>>15], 'last',x[-1][4:7])
  ids=[u[5]>>15 for u,v in pairs]
  print(engine,collections.Counter((hex(u[5]&32767),hex(u[6]&32767),hex(v[5]&32767),hex(v[6]&32767)) for u,v in pairs))
