from pathlib import Path
old=next(Path('..').glob('65-*/候选/bcs/source/kern_gen11.cpp')).read_text()
new=Path('候选/ctx/source/kern_gen11.cpp').read_text()
o=new[new.index('struct AsusCtxPhase'):new.index('// V509: Hook IGHardwareContext::initWithOptions')]
for name,s in [('old',old),('new',new)]:
 for phase,fn in [('Init','IGHardwareContextinitWithOptions'),('Slot','IGHardwareContextwithOptions')]:
  p=s.index('Gen11::'+fn+'(')
  a=s.index('uint32_t lrcaGpuVa =',p);b=s.index('\n}',a)
  body=s[s.index('\n',a):b].replace('return ret;', 'return;').replace('return ctx;', 'return;')
  body=body.replace('asm volatile("wbinvd" ::: "memory");','++cb->flush;').replace('asm volatile("sfence" ::: "memory");','++cb->fence;')
  assert 'asm ' not in body and body.count('++cb->flush;')==1 and body.count('++cb->fence;')==1
  o+='void '+name+phase+'(Dev*cb){uint32_t lrcaGpuVa=0x40000;int v508Count=4;'+body+'\n}\n'
Path('versions.h').write_text(o)
