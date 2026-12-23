import struct
import capstone as c
from capstone.x86 import X86_REG_RIP,X86_OP_IMM,X86_OP_MEM
import subprocess as sp,re
def flow(p):
 syms={}
 for line in sp.check_output(['nm','-n',p],text=True).splitlines():
  if re.match(r'^[a-f0-9]{16} ',line):
   addr,t,s=line.split(maxsplit=2)
   syms[s]=int(addr,16)
 a=syms['__ZL11xeCsbDetailPvPjS0_']
 end=min(v for v in syms.values() if v>a)
 target=syms['__ZL13gOrgCsbDetail']
 sections=sp.check_output(['otool','-l',p],text=True)
 text,size,off=map(lambda x:int(x,0),re.search(r'sectname __text\s+segname __TEXT\s+addr (\S+)\s+size (\S+)\s+offset (\d+)',sections).groups())
 assert text<=a<end<=text+size
 code=p.read_bytes()[off+a-text:off+end-text]
 engine=c.Cs(c.CS_ARCH_X86,c.CS_MODE_64);engine.detail=True
 todo=[(a,0,0)];seen=set();rets=set();sites=set();flush=set()
 while todo:
  pc,n,f=todo.pop()
  if (pc,n,f) in seen:continue
  seen.add((pc,n,f))
  assert a<=pc<end,(hex(pc),hex(end))
  i=next(engine.disasm(code[pc-a:pc-a+15],pc,count=1))
  nxt=pc+i.size
  if i.group(c.CS_GRP_RET):
   rets.add((n,f));continue
  if i.group(c.CS_GRP_CALL):
   op=i.operands[0]
   if op.type==X86_OP_MEM and op.mem.base==X86_REG_RIP and nxt+op.mem.disp==target:
    n+=1;sites.add(hex(pc))
   else:assert op.type==X86_OP_IMM,(hex(pc),i.op_str)
  if i.mnemonic=='clflush':
   assert n==0
   f+=1;flush.add(hex(pc))
   assert next(engine.disasm(code[nxt-a:],nxt,count=1)).mnemonic=='mfence'
  assert n<=1 and f<=1
  if i.group(c.CS_GRP_JUMP):
   if i.operands[0].type!=X86_OP_IMM:
    # clang five-way stats selector, unsigned upper bound checked before jump
    k=pc-a
    assert i.mnemonic=='jmp' and i.op_str=='rdx'
    assert code[k-28:k-25]==bytes.fromhex('83fa04')
    assert code[k-16]==0x77 and code[k-14:k-11]==bytes.fromhex('488d0d')
    assert code[k-7:k]==bytes.fromhex('486314914801ca')
    base=pc-7+struct.unpack_from('<i',code,k-11)[0]
    for delta in struct.unpack_from('<5i',code,base-a):
     todo.append((base+delta,n,f))
    continue
   todo.append((i.operands[0].imm,n,f))
   if i.mnemonic=='jmp':continue
  assert i.mnemonic not in ('ud2','int3')
  todo.append((nxt,n,f))
 print(p.parents[2].name,'states',len(seen),'native sites',sorted(sites),'flush',sorted(flush),'return states',sorted(rets))
 assert rets=={(1,0),(1,1)}
if __name__=='__main__':
 from pathlib import Path
 for q in ['65-*/候选/bcs','66-*/候选/Control','66-*/候选/Rotate']:
  flow(next(Path('..').glob(q+'/candidate-build/*.kext/Contents/MacOS/NootedGreen')))
