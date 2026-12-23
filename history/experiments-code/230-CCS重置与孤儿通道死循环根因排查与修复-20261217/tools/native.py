from pathlib import Path
import re,hashlib,uuid,struct,subprocess,bisect
tgl=Path('/Library/Extensions/AppleIntelTGLGraphics.kext/Contents/MacOS/AppleIntelTGLGraphics')
kc=Path('/System/Library/KernelCollections/SystemKernelExtensions.kc')
io=Path('tmp/IOAcceleratorFamily2-extracted-for-disassembly')
spin=next(Path('/Library/Logs/DiagnosticReports').glob('WindowServer_2026-12-17-213655*spin'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def uid(p):
    buf=p.read_bytes();o=32
    for _ in range(struct.unpack_from('<I',buf,16)[0]):
        cmd,n=struct.unpack_from('<II',buf,o)
        if cmd==0x1b:return str(uuid.UUID(bytes=buf[o+8:o+24])).upper()
        o+=n
assert sha(kc)=='c29d75fc8d22cfa880675fa181917d2159aefda336df665169977a259bea56c8'
assert sha(tgl)==sha(next(Path('..').glob('01-*/系统安装文件/Library/Extensions/AppleIntelTGLGraphics.kext/Contents/MacOS/AppleIntelTGLGraphics')))
txt=spin.read_text()
for p in (io,tgl):
    print(p.name,uid(p),sha(p));assert uid(p) in txt
print('UUIDs match watchdog',spin.name,sha(spin))
b=tgl.read_bytes()
for index,addr in [(0x220,0xce9f8),(0x150,0xd3940),(0x178,0xd3940),(0x180,0xd3940),(0x190,0xd3940),(0x198,0xd3940)]:
    print('vtable',hex(addr),'+16+',hex(index),'->',hex(struct.unpack_from('<Q',b,addr+16+index)[0]))
lut=0x15f6e+struct.unpack_from('<i',b,0x15f6a)[0]
print('LUT',hex(lut),list(b[lut:lut+36]));assert b[lut:lut+36]==bytes([0]*24+[1]*8+[2]*4)
mapping={}
for key,p,base,pattern in [('AppleIntelTGLGraphics',Path('tmp/tgl'),0,r'IGAccelEventMachine(11finishEvent|12eventTimeout)|IGAccelCommandQueue16commandQueueStop|IGScheduler5(6notify|16checkForProgress|15processGPUReset|17getActiveContexts|4bind|6rebind|6unbind|4push|5pause|6resume)|IGScheduler(19halt|21resume)|IGHardwareCommandStreamer5(19setWorkQueueBinding|17getActiveContexts|15processGPUReset|14submitExecList|30contextSwitchInterruptOccurred|16resumeScheduling|13schedDispatch|14evalWorkQueues|22csbProcessIdleToActive|22csbProcessActiveToIdle)|IGHardwareRingBuffer19resetGraphicsEngine'),('IOAcceleratorFamily2',Path('tmp/ioaf-disassembly.txt'),0x14b65000,r'IOAccelEventMachine(Fast)?2\d+(restart_channel|checkGPUProgress|checkChannelProgress|handleFinishChannelRestart|waitForStamp|finishEventE|hardwareErrorEvent|signalHardwareError)|IOAccelCommandQueue\d+stop')]:
    data=p.read_text()
    names=[];extract=[]
    for m in re.finditer(r'^(__Z\w+):\n((?:[0-9a-f]{16}\s+[^\n]*\n)+)',data,re.M):
        name=m[1];off=int(m[2][:16],16)-base;names.append((off,name))
        if re.search(pattern,name):
            extract.append(m[0])
    mapping[key]=sorted(names)
    Path('asm/'+key+'.s').write_text('\n'.join(extract))
    print(key,'methods extracted',len(extract))
assert 'restart_channelEv:' in Path('asm/IOAcceleratorFamily2.s').read_text()
assert '3a87d\t' in Path('asm/AppleIntelTGLGraphics.s').read_text()
def decode(lines):
    for s in lines.splitlines():
        m=re.search(r'\*(\d+)\s+.*?\((AppleIntelTGLGraphics|IOAcceleratorFamily2) \+ (\d+)\) \[.*?\] (\S+)',s)
        if m:
            n=int(m[3]);names=mapping[m[2]]
            off,name=names[bisect.bisect_right(names,(n,'~'))-1]
            print(m[1],m[4],m[2],hex(n),name,hex(n-off))
        elif 'blocked by turnstile' in s or s.startswith('  Thread '):print(s.strip())
print(txt[:txt.index('Command:')])
for tid in ['3df','6f']:
    lines=txt.split('  Thread 0x'+tid+' ',1)[1].split('\n  Thread ',1)[0]
    decode('  Thread 0x'+tid+' '+lines)
