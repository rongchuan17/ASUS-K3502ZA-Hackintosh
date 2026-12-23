"""Read-only extraction for disassembly, never installed or executed."""
from pathlib import Path
import struct,hashlib,subprocess
root=Path(__file__).resolve().parent
src=Path('/System/Library/KernelCollections/SystemKernelExtensions.kc')
b=src.read_bytes(); base=0x14b65000; end=0x153a0000+0xc5b9f3
out=bytearray(b[base:end]);o=32
for _ in range(struct.unpack_from('<I',out,16)[0]):
 c,s=struct.unpack_from('<II',out,o)
 if c==0x19:
  f=struct.unpack_from('<Q',out,o+40)[0]
  if f:struct.pack_into('<Q',out,o+40,f-base)
  for j in range(struct.unpack_from('<I',out,o+64)[0]):
   so=o+72+j*80
   f=struct.unpack_from('<I',out,so+48)[0]
   if f:struct.pack_into('<I',out,so+48,f-base)
 elif c==2:
  for delta in (8,16):
   f=struct.unpack_from('<I',out,o+delta)[0]
   if f:struct.pack_into('<I',out,o+delta,f-base)
 elif c in (0x26,0x29,0x1d,0x1e,0x80000033,0x80000034):
  f=struct.unpack_from('<I',out,o+8)[0]
  if f:struct.pack_into('<I',out,o+8,f-base)
 o+=s
p=root/'IOAcceleratorFamily2-extracted-for-disassembly';p.write_bytes(out)
r=subprocess.run(['/usr/bin/otool','-tvV',str(p)],capture_output=True);(root/'ioaf-disassembly.txt').write_bytes(r.stdout);print('otool',r.returncode,'bytes',len(r.stdout),'stderr',r.stderr[:300]);print('source sha256',hashlib.sha256(b).hexdigest())
