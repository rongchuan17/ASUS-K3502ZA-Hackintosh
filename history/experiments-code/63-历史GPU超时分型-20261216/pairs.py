from pathlib import Path
import struct,collections,hashlib
seen=set()
for p in sorted(Path('..').glob('[2-5]*/**/trace.bin')):
 if p.stat().st_size!=163872:continue
 b=p.read_bytes();h=struct.unpack_from('<8I',b)
 if h[:3]!=(0x31535742,1,4096):continue
 rec=[]
 for i in range(max(h[3]-4095,1),h[3]+1):
  r=struct.unpack_from('<IIQ6I',b,32+(i-1)%4096*40)
  assert r[0]==r[-1]==i
  if r[3]==2:rec.append(r)
 x=[r for r in rec if r[1]==5070]
 count=collections.Counter()
 for j in range(9,len(x)):
  rows=x[j-9:j+1];assert all((u[4]+1)%6==v[4] for u,v in zip(rows,rows[1:]))
  if rows[-1] in seen:continue
  seen.add(rows[-1])
  seq=[(r[5],r[6]) for r in rows]
  s=(0x30019,0x3ff8000);w=(0x3ff801c,0x30004);c=(0x3ff8018,0x30000)
  t=(0x60019,0x3ff8000);d=(0x3ff8018,0x60000)
  if seq[:-1]!=[s,c,s,w,s,c,t,d,t]:continue
  u,v=rows[-2:];pre=next(r for r in reversed(rec) if r[0]<u[0] and r[1]==2086)
  print(str(p).split('/')[1][:2],v[0],'slot',v[4],'stampPtr',hex(pre[5]),'head',pre[6]&0x1ffffc,'raw_matches_12_complete',seq[-1]==d,'prev_same',seq[-1]==seq[-7],'fromSnapshot(us)',(v[2]-pre[2])/1000,'startToEnd(us)',(v[2]-u[2])/1000,'cycle(us)',(v[2]-rows[-7][2])/1000)
