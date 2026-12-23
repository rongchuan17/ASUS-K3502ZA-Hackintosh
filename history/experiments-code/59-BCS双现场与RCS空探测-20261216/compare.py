from pathlib import Path
import struct
for pattern in ['52-*/证据','58-*/现场']:
 p=next(Path('..').glob(pattern))
 def read(name):return (p/(name+'.bin')).read_bytes()
 def ring(name):
  b=read(name);h=struct.unpack_from('<8I',b)
  assert h[4:7]==(40,1,33)
  seq=range(h[3]-h[2]+1,h[3]+1)
  rows=[struct.unpack_from('<IIQ6I',b,32+(i-1)%h[2]*40) for i in seq]
  assert all(x[0]==x[-1]==i for i,x in zip(seq,rows))
  return [x[1:-1] for x in rows if x[3]==2]
 a=ring('trace');b=ring('recent')
 from collections import Counter
 assert Counter(a[-1024:-1])==Counter(b[:-1])
 assert a[-1][2:]==b[-1][2:] and b[-1][0]==9000
 print(p,'matched events',len(b)-1,'freeze time delta us',(b[-1][1]-a[-1][1])/1000)
 assert a[-1][0]==9000
 _,end,_,ch,submitted,returned,_=a[-1]
 t=next(x[1] for x in reversed(a) if x[0]==3073)
 m=read('batch');h=struct.unpack_from('<12I',m)
 assert h[4:10]==(344,1,33,submitted,0,0)
 for j in range(h[3]-1,h[3]+1):
  r=struct.unpack_from('<IIQ4IQ8IQII',m,48+(j-1)%64*344)
  assert r[0]==r[-2]==j and not r[1] and r[15] and r[9]==4*r[8]
  print('batch',r[3:6],'stamp capture us',(r[2]-t)/1000)
 stamp={r[5]:r for r in a if r[0]==1030 and r[3]==33}
 tail=[r for r in a if r[0]==2087 and r[1]<t][-1]
 cpu=[r for r in a if r[0]==1032 and r[3]==33 and r[1]<tail[1] and r[4]==tail[4]][-1]
 assert stamp[returned][1]<cpu[1]<tail[1]<t
 nexts=[round((stamp[i][1]-t)/1e3,3) for i in range(returned+1,submitted+1)]
 print('last tail sample',tail[4],'write stamp deltas us',nexts)
 print('channel',ch,submitted,returned,'elapsed',(end-t)/1e6)
 for ev,ns,e,i,k,v,z in a:
  if ns<t-300000 or ev not in [1030,1032,2087,3073,5071,9000]:continue
  print('%10.3f'%(float(ns-t)/1e3),ev,i,k,v)
 slots=[r for r in a if r[0]==5070]
 pairs=[]
 for j in range(6,len(slots)):
  u,v=slots[j-1:j+1]
  if (u[4]&32767)!=25 or (v[4]&32767) not in (24,28):continue
  prev=slots[j-6]
  assert prev[3]==v[3]
  pairs.append((u[4]>>15,v[5]>>15,prev[5]>>15,prev[4:6]==v[4:6],(v[1]-u[1])/1000,(v[1]-prev[1])/1000))
 print('pairs with history',len(pairs),'same tuple',sum(x[3] for x in pairs),'last',pairs[-1])
 for label,subset in [('ctx12',[x for x in pairs if x[0]==12]),('ctx12 prev6',[x for x in pairs if x[0]==12 and x[2]==6]),('changed prev',[x for x in pairs if x[0]!=x[2]])]:
  print(label,len(subset),'mismatch',sum(x[0]!=x[1] for x in subset),'previous 4',subset[-4:])
