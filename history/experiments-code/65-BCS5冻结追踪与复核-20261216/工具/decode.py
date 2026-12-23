"""Decode frozen 5080..5083 records only. A missing group never implies success."""
from pathlib import Path
from collections import defaultdict
import struct,json,sys
def decode(b):
 magic,v,cap,n,size,frozen,fault,_=struct.unpack_from('<8I',b)
 if (magic,v,size,frozen)!=(0x31535742,1,40,1) or cap not in (1024,4096) or len(b)!=32+40*cap:
  raise ValueError("expected frozen BWS1 v1 ring")
 groups=defaultdict(list)
 freeze=False
 for i in range(max(1,n-cap+1),n+1):
  begin,event,ns,eng,a,x,y,z,end=struct.unpack_from('<IIQ6I',b,32+40*((i-1)%cap))
  if begin!=i or end!=i:raise ValueError("torn slot %d"%i)
  if event==9000 and a==fault:freeze=True
  if eng==2 and 5080<=event<=5083:groups[a].append((event,ns,x,y,z))
 if not freeze:raise ValueError("no matching freeze marker")
 for token,g in groups.items():
  if [e[0] for e in g]!=[5080,5081,5082,5083]:
   raise ValueError("partial or duplicate token %d"%token)
  (_,ns,entry,before,after),(_,_,flags,lo,hi),(_,_,lastLo,lastHi,kind),(_,_,native,copy,check)=g
  slot=flags&15;reason=(flags>>4)&15;polls=(flags>>8)&15
  if flags!=copy or after!=check or slot>=6 or not 1<=reason<=5 or polls>8:raise ValueError('invalid group')
  incoming=flags>>16
  yield dict(token=token,ns=ns,fault=fault,slot=slot,reason=['','pointer','active','moved','expired','stable'][reason],
   polls=polls,refresh=bool(flags&4096),ptr=[entry,before,after],incoming=incoming,
   initial=[lo,hi],last=[lastLo,lastHi],native=[kind,(native>>5)&2047] if flags&8192 else None)
if __name__=='__main__':
 for name in sys.argv[1:]:
  rows=list(decode(Path(name).read_bytes()))
  print(json.dumps(dict(file=name,groups=len(rows),observations=rows)))
