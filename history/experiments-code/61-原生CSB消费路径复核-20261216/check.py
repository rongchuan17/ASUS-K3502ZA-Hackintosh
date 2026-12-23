import re,hashlib,struct,itertools
from pathlib import Path
f=Path('/Library/Extensions/AppleIntelTGLGraphics.kext/Contents/MacOS/AppleIntelTGLGraphics')
data=f.read_bytes()
print('on-disk SHA256',hashlib.sha256(data).hexdigest())
for s in ('44-*/候选/kernel-v9bf/source','56-*/候选/rcs/source'):
 src=next(Path('..').glob(s))
 hdr=(src/'ASUSCsbPointerForceWake.hpp').read_text()
 ref=bytes(int(x,16) for x in re.findall('0x([0-9a-fA-F]{2})',hdr.split('Expected[NativeBytes]={')[1].split('};')[0]))
 assert len(ref)==499
 native=data[0x3b1c2:0x3b3b5]
 mismatch=[i for i in range(len(ref)) if native[i]!=ref[i]]
 print(src,'byte mismatch',mismatch)
 assert all(0x70<=i<0x74 or 0x1e0<=i<0x1e4 for i in mismatch)
def walk(head,writer):
 if writer>5:return []
 out=[]
 while head!=writer:
  head=head+1 if head<5 else 0
  out.append(head)
 return out
for prev in [0,5,7]:
 print('head',prev,'all write snapshots',[(w,walk(prev,w))for w in range(6)])
assert walk(0,0)==[] and walk(5,0)==[0] and walk(7,0)==[0]
for seq in itertools.product(range(6),repeat=2):
 calls=walk(5,seq[0])+walk(seq[0],seq[1])
 if calls==[0,1]:print('two IRQ snapshots compatible with 0,1 and no later slots',seq)
 assert calls!=[0,1] or seq[1]==1
for glob in ['52-*/证据','58-*/现场']:
 d=next(Path('..').glob(glob))
 b=(d/'trace.bin').read_bytes();n=struct.unpack_from('<I',b,12)[0]
 rr=[struct.unpack_from('<IIQ6I',b,32+40*((i-1)%4096)) for i in range(n-4095,n+1)]
 assert all(r[0]==r[-1]==i for i,r in enumerate(rr,n-4095))
 x=[r for r in rr if r[3]==2 and r[1]==5070]
 assert [r[4] for r in x[-4:]]==[4,5,0,1]
 assert all((a[4]+1)%6==b[4] for a,b in zip(x,x[1:]))
 y=next(r for r in rr if r[0]==x[-1][0]+1)
 assert y[1]==5071 and y[3:6]==(2,1,0x888) and ((y[6]>>5)&2047)==6
 assert x[-1][5:7]==(0x3ff801c,0x30004)
 assert rr[-1][1]==9000
 print(d,'slots',len(x),'last four 4 5 0 1','until timeout ms',(rr[-1][2]-y[2])/1e6)
for first,late_lo,late_hi in itertools.product([0x30004,0x60000],[0x3ff801c,0x3ff8018],[0x30004,0x60000]):
 reason=8|({0:0x10,4:0x80}[first&15])|((late_lo&4)<<9)
 print('early_hi,late_lo,late_hi',hex(first),hex(late_lo),hex(late_hi),'reason',hex(reason),'id',late_hi>>15)
 assert (reason==0x888 and late_hi>>15==6)==(first==0x30004 and late_lo==0x3ff801c and late_hi==0x30004)
for glob in ['52-*/证据','58-*/现场']:
 b=(next(Path('..').glob(glob))/'trace.bin').read_bytes()
 n=struct.unpack_from('<I',b,12)[0]
 seq=[struct.unpack_from('<IIQ6I',b,32+40*((i-1)%4096)) for i in range(n-4095,n+1)]
 dec=[r for r in seq if r[3]==2 and r[1] in (5070,5071)]
 count=0
 for raw,out in zip(dec[::2],dec[1::2]):
  assert raw[1]==5070 and out[1]==5071 and raw[4]==out[4]
  lo,hi=raw[5:7]
  if lo not in [0x3ff801c,0x3ff8018]:continue
  assert 0x8000<=hi<0x3ff8000
  reason=8|{0:0x10,4:0x80}[hi&15]|((lo&4)<<9)
  assert (reason,hi>>15)==(out[5],(out[6]>>5)&2047)
  count+=1
 print(glob,'decode checks',count)
assert walk(1,1)==[] and walk(1,2)==[2]
print('no reread while head=1 and pointer=1, next write 2 only decodes 2')
