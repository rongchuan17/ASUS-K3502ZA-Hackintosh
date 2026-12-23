import hashlib,struct,re,subprocess as sp
from pathlib import Path
tgl=Path('/Library/Extensions/AppleIntelTGLGraphics.kext/Contents/MacOS/AppleIntelTGLGraphics')
b=tgl.read_bytes()
assert b==next(Path('..').glob('01-*/系统安装文件/Library/Extensions/AppleIntelTGLGraphics.kext/Contents/MacOS/AppleIntelTGLGraphics')).read_bytes()
print(hashlib.sha256(b).hexdigest(),sp.check_output(['dwarfdump','--uuid',tgl],text=True))
s=sp.check_output(['nm','-n',tgl],text=True)
for name,count in [('rcsRegisters',32),('ccsRegisters',4)]:
 x=int(next(i.split()[0] for i in s.splitlines() if i.endswith(name)),16)
 print(name,hex(x))
 for j in range(count):
  a,c,m,t=struct.unpack_from('<IIBx26s',b,x+36*j)
  print(hex(a),hex(c),m,t.split(b'\0')[0])
asm=sp.check_output(['otool','-tvV',tgl],text=True)
Path("tmp/tgl").write_text(asm)
assert hashlib.sha256(b).hexdigest()=='1b2f5aa3131f9b909fe984877e41d5ebcdb2837572b45e1e901a72a6271515a2'
for i,fn in [(0x178,0x39000),(0x180,0x3906c),(0x188,0x390d8),(0x190,0x380d8)]:
 assert struct.unpack_from('<Q',b,0xd3940+16+i)[0]==fn
 print('IGScheduler5',hex(i),'->',hex(fn))
parts=[]
for m in re.finditer(r'^(__Z\w+):\n((?:[0-9a-f]{16}\s+[^\n]*\n)+)',asm,re.M):
 if re.search(r'IGAccelEventMachine12eventTimeout|IGAccelFIFOChannel22resetHardwareAndReplay|IGScheduler5(15processGPUReset|15prepareGPUReset|5pause|6resume)|IGHardwareCommandStreamer5(15processGPUReset|14submitExecList|15pauseScheduling|16resumeScheduling)|IGHardwareRingBuffer(19resetGraphicsEngine|19resubmitStampToRing)|IntelAccelerator20getDefaultResetValue',m[1]):
  parts.append(m[0])
out='\n'.join(parts)
for addr in (0x16030,0x1613b,0x3900a,0x39030,0x3ad78,0x4ca4c,0x4cadf,0x43778,0x437d1,0x43832,0x4385b,0x380e7,0x3a3c8,0x3a43c,0x3a526,0x3a87d,0x3a88a):
 assert f'{addr:016x}\t' in out,hex(addr)
for addr in (0x84d39,0x4e386):
 line=next(l for l in asm.splitlines() if l.startswith(f'{addr:016x}\t'))
 assert '$0x2, 0x70' in line
 print(line)
Path('evidence/tgl.s').write_text(out)
print('PASS reset path',len(parts))
