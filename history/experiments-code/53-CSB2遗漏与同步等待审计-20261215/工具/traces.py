from pathlib import Path
import struct,collections
w=Path(__file__).resolve().parents[2]
cases=[]
for p in sorted(w.glob('4[0138]-*/证据/**/trace.bin'))+[next(w.glob('52-*/证据/trace.bin'))]:
 data=p.read_bytes()
 h=struct.unpack_from('<8I',data);assert h[:3]==(0x31535742,1,4096) and h[4]==40
 a=[struct.unpack_from('<IIQ6I',data,32+(i-1)%4096*40) for i in range(h[3]-4095,h[3]+1)]
 assert all(v[0]==v[-1]==i for i,v in enumerate(a,h[3]-4095))
 print(str(p.relative_to(w)), 'timeout_ch',h[6],'patched1078',sum(v[1]==1078 for v in a))
 for engine in [0,1,2]:
  x=[v for v in a if v[1]==5070 and v[3]==engine]
  if not x:continue
  pairs=[(u,v) for u,v in zip(x,x[1:]) if (u[4]+1)%6==v[4] and u[6]>>15==2047 and v[5]>>15==2047]
  ids=[u[5]>>15 for u,v in pairs]
  bad=[(u[5]>>15,v[6]>>15) for u,v in pairs if u[5]>>15!=v[6]>>15]
  last=x[-1]
  print(' engine',engine,'adjacent',len(ids),'unique',len(set(ids)),'ID_changes',sum(i!=j for i,j in zip(ids,ids[1:])),'mismatches',bad,'last',last[5]>>15,last[6]>>15,'gap_ms',round((a[-1][2]-last[2])/1e6,3))
  if engine==2:
   changes=0;eligible=0
   for i,v in enumerate(x):
    if i<6 or v[5] not in (0x3ff8018,0x3ff801c): continue
    z=x[i-6]
    if z[4]!=v[4] or z[5] not in (0x3ff8018,0x3ff801c) or z[6]>>15!=v[6]>>15:continue
    if x[i-1][5]>>15!=v[6]>>15:continue
    eligible+=1;changes+=z[5]!=v[5]
    if z[5]!=v[5]:
     u=x[i-1]
     assert u[5]&32767==25 and u[6]==0x3ff8000 and all(t[5]&4==t[6]&4 for t in [v,z])
     assert all((x[k][4]+1)%6==x[k+1][4] for k in range(i-6,i))
     cases.append([u[5],u[6],v[4],z[5],z[6],v[5],v[6]])
   print('  BCS same_slot_same_id',eligible,'different_reason',changes)
import json
print("different reasons",len(cases),collections.Counter(c[3] for c in cases))
(w/Path(__file__).resolve().parents[1]/'证据/reasons.json').write_text(json.dumps(cases))
