"""Offline native control-flow fixture. No Apple module is loaded.
Whitelist only arithmetic/structure access. Redirect every external effect
to a local test function, including the end of the submission path."""
from pathlib import Path
import hashlib,subprocess as sp,struct,re
prev=next(Path('..').glob('230-*'))
tgl=Path('/Library/Extensions/AppleIntelTGLGraphics.kext/Contents/MacOS/AppleIntelTGLGraphics')
io=prev/'tmp/IOAcceleratorFamily2-extracted-for-disassembly'
def read_asm(p,want,archive):
    b=p.read_bytes()
    assert hashlib.sha256(b).hexdigest()==want
    print('identity',p.name,want)
    asm=sp.check_output(['/usr/bin/otool','-tvV',str(p)],text=True).splitlines()[1:]
    assert asm==(prev/'tmp'/archive).read_text().splitlines()[1:]
    return b,{int(l[:16],16):l for l in asm if re.match(r'^[0-9a-f]{16}\s',l)}
blob,t=read_asm(tgl,'1b2f5aa3131f9b909fe984877e41d5ebcdb2837572b45e1e901a72a6271515a2','tgl')
_,i=read_asm(io,'79ea7908eab4580a571ce202dc582a8a06ffdc4871bd19507814dbcb9e3bc975','ioaf-disassembly.txt')
for v,off,target in [(0xd3940,0x148,0x38c52),(0xd3940,0x190,0x380d8),(0xd3940,0x198,0x380ec),(0xd6ed8,0x140,0x4e424),(0xd3f90,0x138,0x3cc98)]:
    assert struct.unpack_from('<Q',blob,v+16+off)[0]==target
    print('vtable',hex(v),'+16+',hex(off),'=',hex(target))
def save(data,tag,ranges):
    rows=[]
    for a,b in ranges:rows.extend(['',*(s for pc,s in data.items() if a<=pc<=b)])
    Path('evidence/'+tag+'.s').write_text('\n'.join(rows)+'\n')
save(t,'tgl',[(0x37d4a,0x37d88),(0x38b46,0x38bbf),(0x3959d,0x395b8),(0x3a210,0x3a272),(0x15f7b,0x1614c),(0x380d8,0x38111),(0x38cd7,0x38d52),(0x3a316,0x3a539),(0x3a65a,0x3aa74),(0x3b236,0x3b318),(0x3bbbc,0x3beb6),(0x3c09d,0x3c0c3),(0x3c196,0x3c1b4),(0x3c920,0x3ca77),(0x3cc98,0x3cc9d),(0x4322e,0x432e6),(0x433ca,0x4349a),(0x4ca1e,0x4cb2a),(0x4e541,0x4e56b),(0x4e636,0x4e66c),(0x7c46c,0x7c5d6),(0x7c8ec,0x7c9a3)])
save(i,'ioaf',[(0x14b69c3b,0x14b69d2d),(0x14b77dcd,0x14b77f00),(0x14b96908,0x14b96928)])
def need(a,term):
    l=(i if a>0xffffff else t)[a]
    assert term in l,l
    print(l)
for pc,s in [(0x3a42a,'resetRing'),(0x4327b,'_memset'),(0x3a446,'updateRingTail'),(0x7c5ca,'0x101c'),(0x3a4d6,'endReset'),(0x7c9a3,'initRingRegisters'),(0x7c47d,'resetRingHead'),(0x7c589,'$0x0, 0x1014'),(0x7c48e,'$0x0, 0x101c'),(0x7c53c,'0x102c'),(0x3a526,'submitExecList'),(0x3a6d2,'0x3a7ab'),(0x3a7ca,'$0x4'),(0x3a87d,'0x1c3c'),(0x3a88a,'*0x138'),(0x3aa21,'(%rax,%rsi)'),(0x3aa39,'$0x1'),(0x4e668,'$0x1, 0x48'),(0x433ca,'0x48'),(0x4347a,'%r8d'),(0x4347e,'*0x148'),(0x38d24,'%rax,2'),(0x3a47a,'$0x2'),(0x3a483,'$0x8'),(0x3bbf5,'$0x8'),(0x3c0a7,'0x50'),(0x3c196,'0x1c3c'),(0x3ca1b,'0x4000'),(0x3ca22,'0x1c40'),(0x3ca68,'0x30'),(0x3b23f,'0xbc'),(0x3b27e,'$0xf'),(0x3b2df,'0x1c04'),(0x14b77e28,'*0x220'),(0x14b77e3e,'0x14b77ef3'),(0x14b77ea0,'*0x160'),(0x14b69c44,'reportGPURestart'),(0x14b69c74,'setErrorOnEventFence'),(0x14b69cce,'guiltyForHardwareReset'),(0x14b69d27,'*0x200'),(0x4ca4c,'*0x168'),(0x4cb04,'submitStampCommand'),(0x4cb1b,'sleepForStamp')]:need(pc,s)
assert [pc for pc,l in t.items() if '0x101c(' in l]==[0x7c48e,0x7c5ca]
assert not any('updateRingTail' in l or '0x101c(' in l for pc,l in t.items() if 0x3a4d6<=pc<=0x3a539 or 0x3a65a<=pc<=0x3aa74)
# Only local buffers. Every indirect or non-local transfer is replaced.
# The single unused MMIO read in processGPUReset is replaced by zero.
blocks=[('unbindContext',0x38b46,0x38bbf),('setBinding',0x3a210,0x3a272),('streamReset',0x3a396,0x3a539),('clearRing',0x4322e,0x4327b),('buildMarker',0x43280,0x432e6),('updateTail',0x7c5b6,0x7c5d6),('finishReset',0x7c99e,0x7c9a3),('initRegs',0x7c46c,0x7c4a6),('clearHead',0x7c574,0x7c5b5)]
redirect={0x38bbf:'setBinding',0x3a422:'begin',0x3a42a:'clearRing',0x3a43c:'buildMarker',0x3a446:'updateTail',0x3a46e:'sameContext',0x3a4ae:'buildMarker',0x3a4ce:'noteRef',0x3a4d6:'finishReset',0x3a502:'enableIRQ',0x3a526:'observeSubmit',0x43265:'storage',0x4327b:'zeroRing',0x43296:'space',0x432a1:'reserve',0x432b4:'marker',0x432c2:'emit',0x7c5c5:'storage',0x7c9a3:'initRegs',0x7c475:'initAddress',0x7c47d:'clearHead',0x7c489:'storage',0x7c4a6:'control',0x7c584:'storage',0x7c5a0:'storage'}
ops=set('shrq rolq orq leal movslq movzbl testb cmpl testl pushq popq movq movl movb movslq movzbl shrq shlq andl andq orl leaq incl addl addq subq subl testq testl testb cmpq cmpb cmpl btq xorl retq'.split())
out=['.text'];seen=set()
for name,a,b in blocks:
    out+=['.globl _'+name,'_'+name+':']
    for pc,l in t.items():
        if not a<=pc<=b:continue
        code=l[16:].strip().split('##')[0].strip()
        op=code.split()[0];arg=code[len(op):].strip()
        if pc in redirect:
            assert op in ['callq','jmp'];seen.add(pc)
            code=op+' _'+redirect[pc]
        elif pc==0x3a404:
            assert arg=='(%rcx,%rdx), %ecx'
            code='xorl %ecx, %ecx'
        elif op in ['jmp','je','jne','jb','ja','jbe']:
            dest=int(arg,16);assert a<=dest<=b and dest in t
            code=op+' L%x'%dest
        else:
            assert op in ops and '%rip' not in arg and not re.search('[;#]',arg),l
        out+=['L%x:'%pc,'  '+code]
assert seen==set(redirect)
Path('tmp/local.s').write_text('\n'.join(out)+'\n')
print('local arithmetic/control fixture',len(blocks),'blocks',len(seen),'redirected transfers, 1 device read suppressed')
save(i,'requests',[(0x14b77408,0x14b774af),(0x14b77ce6,0x14b77da8),(0x14b77dcd,0x14b77e3e),(0x14b77fa8,0x14b77fc4),(0x14b781ab,0x14b781bc),(0x14b968a2,0x14b968ad)])
for pc,s in [(0x14b77478,'0x98'),(0x14b77488,'%r14,4'),(0x14b774a2,'0x94'),(0x14b774a8,'0x90'),(0x14b77cfb,'$0x4, 0x94'),(0x14b77d34,'0x90'),(0x14b77dcd,'0x94'),(0x14b77dd3,'$0x2'),(0x14b77dd6,'0x14b77df2'),(0x14b77de4,'*0x218'),(0x14b77e28,'*0x220'),(0x14b77fa8,'0x98'),(0x14b77fb8,'%rcx,4'),(0x14b77fbb,'0x94'),(0x14b781b8,'%r15,4'),(0x14b968a5,'$0x2'),(0x14b968ad,'signalHardwareError'),(0x3a3d4,'0xb8'),(0x3a3db,'0x130'),(0x3a3ea,'0x38'),(0x3a3ee,'0xaa0'),(0x38d14,'0x18')]:need(pc,s)
