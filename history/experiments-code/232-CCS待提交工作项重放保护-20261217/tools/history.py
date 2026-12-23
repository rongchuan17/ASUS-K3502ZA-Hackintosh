"""Verify the evidence for the replay guard using matching Apple binaries and the real historical snapshots."""
import hashlib, re, struct, json
from pathlib import Path
d=next(Path('..').glob('230-*'))
tgl=Path('/Library/Extensions/AppleIntelTGLGraphics.kext/Contents/MacOS/AppleIntelTGLGraphics').read_bytes()
digest=lambda b:hashlib.sha256(b).hexdigest()
assert digest(tgl)=='1b2f5aa3131f9b909fe984877e41d5ebcdb2837572b45e1e901a72a6271515a2'
print('TGL SHA256',digest(tgl))
asm=(d/'tmp/tgl').read_text()
found=[]
for m in re.finditer(r'^(__Z\w+):\n((?:[0-9a-f]{16}\s+[^\n]*\n)+)',asm,re.M):
 if re.search('IGScheduler54push|IGHardwareCommandStreamer5(15processGPUReset|14submitExecList|14evalWorkQueues|22csbProcessActiveToIdle)|IGHardwareRingBuffer(19resubmitStampToRing|Compute18commitStampCommand)',m[1]):
  found.append(m[0])
excerpt='\n'.join(found)
for addr,item in [(0x38cf3,'$0x5'),(0x38d14,'0x18('),(0x38d28,'0x1c('),(0x3be10,'0x10('),(0x3ca1b,'0x4000('),(0x3ca22,'0x1c40('),(0x3a3a9,'0x1c04('),(0x3a3c8,'0x3a52b'),(0x3a42f,'0x18('),(0x3a43c,'resubmitStampToRing'),(0x3a475,'0x1c('),(0x3a526,'submitExecList'),(0x3a6a1,'0x30('),(0x3a6a9,'0x38('),(0x432b4,'*0x140'),(0x4e541,'0x38('),(0x4e56b,'0x10(')]:
 l=next(l for l in excerpt.splitlines() if l.startswith('%016x'%addr))
 assert item in l
 print(l)
assert struct.unpack_from('<Q',tgl,0xd6ed8+16+0x140)==(0x4e424,)
assert '00000000000d6ed8 S __ZTV27IGHardwareRingBufferCompute' in (d/'tmp/syms').read_text()
print('Compute vtable 0xd6ed8 + 16 + 0x140 -> 0x4e424')
Path('evidence/tgl.s').write_text(excerpt)
def values(b,off,fmt):return struct.unpack_from('<'+fmt,b,off)
for n in ['159','183']:
 p=next(Path('..').glob(n+'-*'))
 expected=json.loads((d/'evidence'/(n+'.json')).read_text())
 def load(key):
  b=(p/(key+'.bin')).read_bytes()
  assert digest(b)==expected[key]['sha256']
  return b
 g,u,x=map(load,['gpu-reset-v1','ui-timeout-v1','timeout-stranded-diag-v1'])
 assert values(g,0,'3I')==(0x31525047,1,8) and values(u,0,'3I')==(0x31474955,1,8)
 idx=values(g,12,'I')[0]
 o=32+(idx-1)*384
 assert values(g,o,'3I')==(idx,0,1) and values(g,o+376,'I')==(idx,)
 end=values(g,o+48,'Q')[0]
 pre,mid,post=[values(g,o+j,'4I6Q') for j in [120,248,312]]
 b=pre[1]
 assert pre==mid and pre[0]==pre[3]==1 and pre[5+2*b] and sum(bool(i) for i in pre[5:9])==1
 assert post[:4]==(1,1-b,7,0) and post[4:]==pre[4:]
 print(n,'RCS primary, CCS sibling: same stream and EL0 item, bank',b,'->',post[1],'CSB',pre[2],'->',post[2],'flag 1 -> 0; progress',post[-1])
 for i in range(values(u,12,'I')[0]):
  a=32+i*352; start=values(u,a+8,'Q')[0]
  if start<=end:continue
  assert values(u,a,'I')==values(u,a+348,'I')==(i+1,)
  channel=values(u,a+4,'I')[0]; calls,prog=values(u,a+84,'I')[0],values(u,a+164,'I')[0]
  pair=values(u,a+72,'2I')
  assert pair==values(u,a+152,'2I') and calls==1 and not values(u,a+336,'Q')[0]
  print(' UI index',channel,'start after reset ms',round((start-end)/1e6,3),'elapsed ms',round((values(u,a+88,'Q')[0]-start)/1e6,3),'stamps',pair,'progressResult',prog)
  if values(u,a+240,'I')==(3,):
   assert values(u,a+176,'Q')[0]==post[4]
   occupied=sum(bool(v) for v in values(u,a+200,'4Q'))
   print(' same CCS streamer, progress delta',values(u,a+232,'Q')[0]-post[-1],'occupied',occupied)
 for i in range(values(x,12,'I')[0]):
  v=values(x,64+80*i,'Q18I')
  if v[0]>end:print(' stranded',v[1],'flag/empty/pending/wait/binding',v[6:11],'head/tail/wake/valid',v[-4:])
