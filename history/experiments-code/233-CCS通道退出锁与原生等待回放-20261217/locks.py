"""Read-only analysis of the matching 25G241 kernel collections and watchdog."""
from pathlib import Path
import re,struct,hashlib,uuid,bisect,collections,mmap,subprocess
prev=next(Path('..').glob('230-*/'))
tmp=prev/'tmp'
spin=next(Path('/Library/Logs/DiagnosticReports').glob('WindowServer_2026-12-17-213655*spin'))
kc=Path('/System/Library/KernelCollections')
tgl=Path('/Library/Extensions/AppleIntelTGLGraphics.kext/Contents/MacOS/AppleIntelTGLGraphics')
def check(path,want=None):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for part in iter(lambda:f.read(1048576),b''):h.update(part)
    print(path.name,h.hexdigest())
    if want:assert h.hexdigest()==want
check(spin,'efb92acb504d17e83ec3a3bed36c573f2638b71d25cdd858fcaba41f88694e06')
txt=spin.read_text()
def cmds(b,z=0):
    o=z+32
    for _ in range(struct.unpack_from('<I',b,z+16)[0]):
        c,n=struct.unpack_from('<II',b,o)
        yield o,c
        o+=n
def symbols(b,z=0):
    ret=[]
    for o,c in cmds(b,z):
        if c==0x1b:
            uid=str(uuid.UUID(bytes=b[o+8:o+24])).upper()
            assert uid in txt
            print('watchdog UUID match',uid)
        if c==2:
            t,k,s,l=struct.unpack_from('<4I',b,o+8)
            for j in range(k):
                i,a=struct.unpack_from('<I4xQ',b,t+16*j)
                if a and i<l:ret.append((a,b[s+i:b.find(b'\0',s+i)].decode()))
    return sorted(ret)
boot=kc/'BootKernelExtensions.kc'
sys=kc/'SystemKernelExtensions.kc'
check(boot)
check(sys,'c29d75fc8d22cfa880675fa181917d2159aefda336df665169977a259bea56c8')
with boot.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as b:
    base=min(struct.unpack_from('<Q',b,o+24)[0] for o,c in cmds(b) if c==0x19)
    z=next(struct.unpack_from('<Q',b,o+16)[0] for o,c in cmds(b) if c==0x80000035 and b[o+32:o+49]==b'com.apple.kernel\0')
    ks=collections.defaultdict(list)
    for a,s in symbols(b,z):ks[a].append(s)
    print('lowest boot segment',hex(base))
with sys.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as b:
    for j,s in [(0x1000c,'IOLockAlloc'),(0x10012,'IOLockLock'),(0x10018,'IOLockUnlock'),(0x101f8,'IOLockTryLock'),(0x10366,'thread_block'),(0x10c30,'assert_wait_deadline'),(0x10cae,'thread_wakeup_prim'),(0x100d8,'clock_interval_to_deadline'),(0x10312,'absolutetime_to_nanoseconds'),(0x100cc,'clock_get_uptime'),(0x1002a,'IOSleep'),(0x10132,'OSIncrementAtomic'),(0x1012c,'OSDecrementAtomic')]:
        assert b[j:j+2]==b'\xff\x25'
        p=j+6+struct.unpack_from('<i',b,j+2)[0]; v=struct.unpack_from('<Q',b,p)[0]
        assert (v>>30)&3==0
        addr=base+(v&0x3fffffff)
        print('stub',hex(j),hex(p),hex(v),hex(addr),*ks[addr])
        assert '_'+s in ks[addr]
io=tmp/'IOAcceleratorFamily2-extracted-for-disassembly'
check(io,'79ea7908eab4580a571ce202dc582a8a06ffdc4871bd19507814dbcb9e3bc975')
check(tgl,'1b2f5aa3131f9b909fe984877e41d5ebcdb2837572b45e1e901a72a6271515a2')
names=symbols(io.read_bytes());symbols(tgl.read_bytes())
def name(a):return names[bisect.bisect_right(names,(a,'~'))-1][1]
def dis(p,source):
    raw=subprocess.check_output(['/usr/bin/otool','-tvV',str(p)])
    old=source.read_bytes()
    assert raw.splitlines()[1:]==old.splitlines()[1:]
    return {int(l[:16],16):l for l in raw.decode().splitlines() if re.match(r'^[a-f0-9]{16}\s',l)}
ioasm=dis(io,tmp/'ioaf-disassembly.txt')
tglasm=dis(tgl,tmp/'tgl')
def excerpt(d,ranges,out):
    rows=[]
    for a,b in ranges:
        if d is ioasm:rows.append('# '+name(a))
        rows.extend(l for k,l in d.items() if a<=k<=b)
        rows.append('')
    Path('evidence/'+out+'.s').write_text('\n'.join(rows))
excerpt(ioasm,[(0x14b909b0,0x14b909f7),(0x14b91495,0x14b914cd),(0x14b919eb,0x14b91a20),(0x14ba96b4,0x14ba97f7),(0x14ba9ec0,0x14ba9f9a),(0x14babdc3,0x14babe19),(0x14bac290,0x14bac2ae),(0x14b95810,0x14b95950),(0x14b77954,0x14b77dbb),(0x14b773e6,0x14b776b8)],'locks')
excerpt(ioasm,[(0x14b9f417,0x14b9f421),(0x14ba382e,0x14ba388e),(0x14b76f8a,0x14b7707d),(0x14b7726e,0x14b773e5),(0x14b77dbc,0x14b77ff8),(0x14b78256,0x14b78281),(0x14b967ae,0x14b96929)],'timer')
excerpt(tglasm,[(0x15c82,0x15cb8),(0x15e90,0x15ed0),(0x2f236,0x2f273)],'tgl')
for a,k in [(0x14ba978c,'0x10012'),(0x14ba97bc,'stopLocked'),(0x14ba97f2,'0x10018'),(0x14ba96f8,'0x9e8'),(0x14b958dd,'*0x238'),(0x14b958f4,'handleFinishChannelRestart'),(0x14b958f9,'0x14b958ce'),(0x14b77a4e,'0x10366'),(0x14b77da2,'restart_channel'),(0x14b77505,'0x101f8'),(0x14b77670,'0x10cae'),(0x14b77692,'0x1002a'),(0x14b77cfb,'$0x4'),(0x14b9f417,'0x500000000'),(0x14b96847,'0x44b82fa09b5a53'),(0x14b9685c,'0xcf0'),(0x14b968c4,'(%r13)'),(0x14b77f99,'*0x1d0'),(0x2f25a,'finishEvent'),(0x15ea8,'*0x198')]:
    assert k in (tglasm if a<0x100000 else ioasm)[a]
print('Watchdog direct turnstile waiters, grouped across samples')
wait=collections.defaultdict(set)
for line in txt.splitlines():
    m=re.match(r'  Thread (0x\w+)\s',line)
    if m:tid=m[1];frame=None
    m=re.search(r'\(IOAcceleratorFamily2 \+ (\d+)\)',line)
    if m:frame=int(m[1])
    elif re.search(r'\(\w+ \+ \d+\)',line) and '(kernel +' not in line:frame=None
    if 'waiting for kernel_task [0] thread 0x6f)' not in line:continue
    m=re.search(r'\*(\d+)\s+.*\) (\d+)(?:-(\d+))?$',line)
    assert m,line
    r=set(range(int(m[2]),int(m[3] or m[2])+1));assert len(r)==int(m[1])
    wait[tid,frame]|=r
counts=collections.Counter()
for (tid,off),samples in wait.items():
    if off is None:
        print(tid,len(samples),'other, no IOAF attribution');continue
    a=0x14b65000+off
    assert 'callq\t0x10012' in ioasm[a-5]
    prevline=ioasm[max(x for x in ioasm if x<a-5)]
    assert '0x88(' in prevline
    role='event' if 'hardwareErrorEvent' in name(a) else 'accelerator'
    assert (role=='event' and samples==set(range(5,11))) or (role=='accelerator' and samples==set(range(1,13)))
    counts[role]+=1
    print(tid,len(samples),role,hex(off),name(a),prevline)
assert counts=={'accelerator':9,'event':1} and len(wait)==12
print('PASS',counts)
archive=(prev/'evidence/stack.log').read_text()
print('Whole report differs from earlier digest in 230. Comparing archived header and thread frames separately.')
h=txt[:txt.index('Command:')].strip()
print('header match',h in archive)
for tid in ['3df','6f']:
    header='Thread 0x'+tid+' '
    old=archive.split(header,1)[1].split('\nThread ',1)[0].strip()
    new=txt.split('  '+header,1)[1].split('\n  Thread ',1)[0].strip()
    assert old.splitlines()[0]==new.splitlines()[0]
    frames=[(n,r,k,int(o,16)) for n,r,k,o in re.findall(r'^(\d+) (\S+) (IOAcceleratorFamily2|AppleIntelTGLGraphics) (0x\w+)',old,re.M)]
    current=[(n,r,k,int(o)) for n,k,o,r in re.findall(r'\*(\d+)\s+.*?\((AppleIntelTGLGraphics|IOAcceleratorFamily2) \+ (\d+)\) \[.*?\] (\S+)',new)]
    assert frames==current and len(frames)>0
    for line in old.splitlines():
        if 'blocked by turnstile' in line: assert line in new
    print('archived thread metadata and graphics frame samples matched',tid,len(frames))
