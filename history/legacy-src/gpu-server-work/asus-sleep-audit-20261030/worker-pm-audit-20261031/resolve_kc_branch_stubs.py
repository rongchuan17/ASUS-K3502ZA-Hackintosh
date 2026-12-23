#!/usr/bin/env python3
"""Read-only System KC x86 chained branch/GOT analysis; kernel symbols are offline."""
from pathlib import Path
import struct,json,hashlib,re
p=Path(__file__).resolve().parent
src=Path('/System/Library/KernelCollections/SystemKernelExtensions.kc');b=src.read_bytes();o=32
for _ in range(struct.unpack_from('<I',b,16)[0]):
 c,n=struct.unpack_from('<II',b,o)
 if c==0x80000034:fixup=struct.unpack_from('<I',b,o+8)[0]
 o+=n
h=struct.unpack_from('<7I',b,fixup);assert h[0]==0
st=fixup+h[1];cnt=struct.unpack_from('<I',b,st)[0];members=set()
for i in range(cnt):
 rel=struct.unpack_from('<I',b,st+4+4*i)[0]
 if not rel:continue
 x=st+rel;size,pg,fmt,seg,mp,np=struct.unpack_from('<IHHQIH',b,x)
 assert fmt==11 and pg==4096 and size>=22+np*2
 for pi in range(np):
  start=struct.unpack_from('<H',b,x+22+pi*2)[0]
  if start==0xffff:continue
  assert not start&0x8000 # unsupported multi-start: refuse
  at=seg+pi*pg+start;end=seg+(pi+1)*pg
  while True:
   assert at+8<=end and at not in members;members.add(at)
   raw=struct.unpack_from('<Q',b,at)[0];step=(raw>>51)&0xfff
   if not step:break
   at+=step # format11 stride=1
symbols={}
for line in (p/'kernel-kc-symbols.txt').read_text().splitlines():
 parts=line.split()
 if len(parts)>3 and parts[0].startswith('ffffff'):symbols.setdefault(int(parts[0],16),[]).append(parts[-1])
expected={0x10012:'_IOLockLock',0x10018:'_IOLockUnlock',0x1012c:'_OSDecrementAtomic',0x10132:'_OSIncrementAtomic',0x101ce:'_kernel_debug'}
def pointer(stub):
 assert b[stub:stub+2]==b'\xff\x25'
 got=stub+6+struct.unpack_from('<i',b,stub+2)[0];assert got in members
 raw=struct.unpack_from('<Q',b,got)[0]
 return got,raw
bases=[]
for stub,name in expected.items():
 got,raw=pointer(stub);assert ((raw>>30)&3)==0 and raw>>63==0
 matches=[a for a,ns in symbols.items() if name in ns];assert len(matches)==1
 bases.append(matches[0]-(raw&0x3fffffff))
assert len(set(bases))==1;base=bases[0];rows=[]
for stub in range(0x10000,0x24000,6):
 if b[stub:stub+2]!=b'\xff\x25':continue
 got=stub+6+struct.unpack_from('<i',b,stub+2)[0]
 if got not in members:continue
 raw=struct.unpack_from('<Q',b,got)[0]
 if ((raw>>30)&3)!=0 or raw>>63:continue
 target=base+(raw&0x3fffffff)
 if target in symbols:rows.append({'stub':hex(stub),'got':hex(got),'raw':hex(raw),'target':hex(target),'symbols':symbols[target]})
result={'source_sha256':hashlib.sha256(b).hexdigest(),'format':11,'stride':1,'fixup_chain_members':len(members),'cache0_base_inferred_from_five_exact_symbols':hex(base),'base_five_checks_identical':True,'rows':rows,'scope':'Offline chain membership + exact symbol matches. No same-boot live-code attestation.'}
(p/'branch-stub-resolved.json').write_text(json.dumps(result,indent=2)+'\n')
mapping={int(r['stub'],16):'/'.join(r['symbols']) for r in rows}
for srcname,outname in [('ioaccel-pm-selected.asm','ioaccel-pm-resolved.asm'),('iographics-pm-selected.asm','iographics-pm-resolved.asm')]:
 f=p/srcname
 if f.exists():
  text=re.sub(r'(callq\s+|jmp\s+)(0x[0-9a-f]+)',lambda m:m[0]+(' ## '+mapping[int(m[2],16)] if int(m[2],16) in mapping else ''),f.read_text())
  (p/outname).write_text(text)
print(json.dumps({'matched_kernel_stubs':len(rows),'chain_members':len(members),'five_base_checks_passed':True}))
