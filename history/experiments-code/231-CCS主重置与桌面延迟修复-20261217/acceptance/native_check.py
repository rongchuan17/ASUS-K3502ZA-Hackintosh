from pathlib import Path
from hashlib import sha256
import re,subprocess as sp,struct
folder=Path(__file__).resolve().parent
prev=next(folder.parents[1].glob('230-*/tmp'))
tgl=Path('/Library/Extensions/AppleIntelTGLGraphics.kext/Contents/MacOS/AppleIntelTGLGraphics')
io=prev/'IOAcceleratorFamily2-extracted-for-disassembly'
for p,want in [(tgl,'1b2f5aa3131f9b909fe984877e41d5ebcdb2837572b45e1e901a72a6271515a2'),(io,'79ea7908eab4580a571ce202dc582a8a06ffdc4871bd19507814dbcb9e3bc975')]:
    assert sha256(p.read_bytes()).hexdigest()==want
    print(p.name,want)
syms=sp.check_output(['/usr/bin/nm','-n',str(tgl)],text=True)
relocs=sp.check_output(['/usr/bin/otool','-rv',str(tgl)],text=True)
vt=int(re.search(r'^(\w+) S __ZTV18IGAccelFIFOChannel$',syms,re.M)[1],16)+16
rel=next(l for l in relocs.splitlines() if l.startswith('%08x '%(vt+0x160)))
assert 'IOAccelFIFOChannel27restartEv' in rel
print('vtable +16',hex(vt),rel)
reset=struct.unpack_from('<Q',tgl.read_bytes(),vt+0x200)[0]
assert reset==0x4ca1e and re.search(r'^%016x T __ZN18IGAccelFIFOChannel22resetHardwareAndReplayEv$'%reset,syms,re.M)
print('vtable +16 +0x200',hex(reset))
for f,name,pattern,checks in [
 (prev/'ioaf-disassembly.txt','ioaf',r'IOAccelFIFOChannel27restart|IOAccelCommandQueue(18setSubmissionError|23affectedByHardwareReset)|IOAccelFenceMachine(22guiltyForHardwareReset|26setErrorOnEventFenceWithID)|EventMachineFast224deviceTerminatedUnlocked|EventMachine215restart_channel|EventMachineFast211finishEventE',[(0x14b77e3e,'0x14b77ef3'),(0x14b77ea0,'*0x160'),(0x14b69d27,'*0x200'),(0x14b83f59,'0xc0'),(0x14b96a1c,'(%r8)'),(0x14b958f9,'jmp')]),
 (prev/'tgl','tgl',r'IGAccelFIFOChannel(22resetHardwareAndReplay|18submitStampCommand)|IGHardwareRingBuffer19resubmitStampToRing|IGHardwareCommandStreamer515processGPUReset|IOAccelCommandQueue23affectedByHardwareReset',[(0x4cadf,'*0x180'),(0x4cb04,'submitStampCommand'),(0x4cb1b,'sleepForStamp'),(0x3a3c8,'0x3a52b'),(0x3a43c,'resubmitStampToRing'),(0x3a4ae,'resubmitStampToRing')])]:
    excerpt='\n'.join(m[0] for m in re.finditer(r'^(__Z\w+):\n((?:[0-9a-f]{16}\s+[^\n]*\n)+)',f.read_text(),re.M) if re.search(pattern,m[1]))
    for a,term in checks:
        line=next(l for l in excerpt.splitlines() if l.startswith('%016x'%a))
        assert term in line
        print(line)
    (folder/(name+'-termination.s')).write_text(excerpt)
