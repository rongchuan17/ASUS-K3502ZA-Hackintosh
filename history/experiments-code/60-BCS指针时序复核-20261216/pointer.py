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
 import re,csv
 def mm(addr):
  g=next(p.glob('*.gpuRestart')).read_text()
  line=re.search('^0x%08x +: (.*)$'%(addr&~31),g,re.M)[1]
  return int(line.split()[(addr&31)//4],16)
 indices=[i for i,x in enumerate(a) if x[0]==2086]
 rows=[]
 for i,j in zip(indices,indices[1:]+[len(a)]):
  group=a[i:j];ptr=group[0][4]&15
  raw=[x for x in group if x[0]==5070]
  states=[x for x in group if x[0]==3072]
  dec=[x for x in group if x[0]==5071]
  assert len(raw)==len(states)==len(dec)==2
  u,v=raw
  assert (u[3]+1)%6==v[3] and u[4]&32767==25 and v[4]&32767 in (24,28)
  assert states[1][4]==u[4]>>15 and ((dec[1][5]>>5)&2047)==v[5]>>15
  assert v[3]==dec[1][3] and dec[1][4] in (24,2184)
  rows.append((ptr,u[3],v[3],u[4]>>15,v[5]>>15,dec[1][4],(u[1]-group[0][1])/1e3,(v[1]-u[1])/1e3,(v[1]-group[0][1])/1e3))
 assert len(rows)*2==sum(r[0]==5070 for r in a)
 with open(p.parent.name[:2]+'.csv','w') as f:
  c=csv.writer(f);c.writerow('ptr,start_slot,end_slot,active,reported,reason,to_start_us,between_us,to_end_us'.split(','));c.writerows(rows)
 print('final MMIO',hex(mm(0x223a0)),hex(mm(0x22378)),hex(mm(0x2237c)))
 print('last',rows[-1])
 for label,subset in [('all',rows),('start slot 0 ctx12', [r for r in rows if r[1]==0 and r[3]==12]),('start 0 ptr 0',[r for r in rows if r[1]==r[0]==0])]:
  print(label,len(subset),Counter(('start' if r[0]==r[1] else 'end' if r[0]==r[2] else 'other',r[3]==r[4]) for r in subset))
  if label!='all':print('longer than incident and correct',sum(r[8]>=rows[-1][8] and r[3]==r[4] for r in subset))
 assert u[4:6]==(0x60019,0x3ff8000) and v[3:6]==(1,0x3ff801c,0x30004)
 assert mm(0x223a0)&15==1
 with open(p.parent.name[:2]+'.in','w') as f:print(*(hex(x) for x in [v[4],v[5],mm(0x22378),mm(0x2237c)]),file=f)
