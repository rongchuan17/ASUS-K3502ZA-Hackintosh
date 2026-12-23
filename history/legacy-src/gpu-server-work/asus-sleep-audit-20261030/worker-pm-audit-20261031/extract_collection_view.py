#!/usr/bin/env python3
"""Analysis-only file-offset rebasing, never creates installable kexts."""
from pathlib import Path
import argparse,hashlib,json,struct,uuid
ap=argparse.ArgumentParser();ap.add_argument('collection');ap.add_argument('bundle');ap.add_argument('uuid');ap.add_argument('output');a=ap.parse_args()
b=Path(a.collection).read_bytes()
def cmds(buf,base):
 p=base+32
 for _ in range(struct.unpack_from('<I',buf,base+16)[0]):
  c,n=struct.unpack_from('<II',buf,p);assert n>=8 and p+n<=len(buf)
  yield c,p,n;p+=n
found=[]
for c,p,n in cmds(b,0):
 if c==0x80000035:
  va,fo,so=struct.unpack_from('<QQI',b,p+8)
  if b[p+so:p+n].split(b'\0')[0].decode()==a.bundle:found.append((va,fo))
assert len(found)==1
va,base=found[0];assert struct.unpack_from('<I',b,base)[0]==0xfeedfacf
actual=[str(uuid.UUID(bytes=b[p+8:p+24])).upper() for c,p,n in cmds(b,base) if c==0x1b]
assert actual==[a.uuid.upper()]
v=bytearray(b[base:])
def shift(at,bits=32):
 fmt='<Q' if bits==64 else '<I';x=struct.unpack_from(fmt,v,at)[0]
 if x: assert x>=base;struct.pack_into(fmt,v,at,x-base)
for c,p,n in cmds(v,0):
 if c==0x19:
  shift(p+40,64)
  for j in range(struct.unpack_from('<I',v,p+64)[0]):
   q=p+72+j*80;shift(q+48);shift(q+56)
 elif c==2:
  shift(p+8);shift(p+16)
 elif c==0xb:
  for d in [32,40,48,56,64,72]:shift(p+d)
 elif c in [0x26,0x29,0x1d,0x1e,0x80000033,0x80000034]:shift(p+8)
 elif c in [0x22,0x80000022]:
  for d in [8,16,24,32,40]:shift(p+d)
out=Path(a.output);assert not out.exists();out.write_bytes(v)
meta={'bundle':a.bundle,'uuid':actual[0],'source_collection':a.collection,'collection_sha256':hashlib.sha256(b).hexdigest(),'original_header_offset':hex(base),'preferred_header_vmaddr':hex(va),'view':str(out),'bytes':len(v),'warning':'Analysis-only changed file offsets, unchanged segment contents. Never install/load.'}
out.with_suffix(out.suffix+'.json').write_text(json.dumps(meta,indent=2)+'\n');print(json.dumps({'bundle':a.bundle,'uuid':actual[0],'bytes':len(v)}))
