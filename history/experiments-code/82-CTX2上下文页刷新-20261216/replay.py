from pathlib import Path
ref=next(Path('..').glob('79-*'))
a=(ref/'候选/ctx/source/kern_gen11.cpp').read_text()
b=Path('候选/ctx2/source/kern_gen11.cpp').read_text()
m=(ref/'model.cpp').read_text().split('#include "versions.h"')[0]
m=m.replace('[128]','[1024]').replace('struct Dev{','''#include "page.hpp"
struct Dev{
 uint32_t cpu[1024]{},other[1024]{};
 uint64_t dirty=0;
 void writeback(unsigned line){
  if(dirty&(1ULL<<line)){
   memcpy(pages[1]+line*16,cpu+line*16,64);
   dirty &= ~(1ULL<<line);
  }
 }
 void all(){for(unsigned i=0;i<64;i++)writeback(i);++flush;}
''')
m+=a[a.index('struct AsusCtxPhase'):a.index('// V509: Hook IGHardwareContext::initWithOptions')]
m+='''
static uint64_t ctx2Stats[AsusCtx2::Count];
static AsusCtx2::Result tryCtx2(Dev *d,uint32_t idx,uint64_t &expected){
 expected=0x2200000003ULL; if(d->flags&16)expected^=4096;
 constexpr uint64_t va=0xffffff8000050000ULL;
 return AsusCtx2::attempt(va,idx,[d](uint64_t){return d->flags&8?0u:0x2200000u;},
 [d](uint32_t i){return uint64_t(d->readReg32(GGTT_PTE_HI(i)))<<32|d->readReg32(GGTT_PTE_LO(i));},
 [d](uint64_t){return d->dirty&1?d->cpu[1]:d->pages[1][1];},
 [d](uint64_t){for(unsigned i=0;i<4096;i+=64)d->writeback(i/64);});
}
'''
for name,s in [('A',a),('B',b)]:
 for tag,fn in [('Init','IGHardwareContextinitWithOptions'),('Slot','IGHardwareContextwithOptions')]:
  i=s.index('uint32_t lrcaGpuVa =',s.index('Gen11::'+fn+'('))
  t=s[s.index('\n',i):s.index('\n}',i)].replace('return ret;', 'return;').replace('return ctx;', 'return;')
  t=t.replace('asm volatile("wbinvd" ::: "memory");','cb->all();').replace('asm volatile("sfence" ::: "memory");','++cb->fence;')
  assert 'asm ' not in t and 'cb->all()' in t
  m+='void '+name+tag+'(Dev*cb){auto *that=cb;uint32_t lrcaGpuVa=0x40000;'+t+'\n}\n'
m+='''
static uint32_t r=821;
uint32_t rand32(){return r=r*1664525u+1013904223u;}
int main(){
 const uint32_t h[]={0x11081019,0xffffff,0x11001005,0,0xbfbfbf,0x11001003,0x11000005,~0u};
 unsigned saved=0;
 for(unsigned t=0;t<65536;t++){
  Dev x;x.flags=t%16+((t>>14)&1)*16;
  for(unsigned j=0;j<1024;j++){
   x.cpu[j]=rand32();x.pages[1][j]=rand32();x.pages[2][j]=rand32();
  }
  x.pages[1][1]=h[(t>>4)&7];x.cpu[1]=h[(t>>7)&7];x.pages[2][1]=h[(t>>10)&7];
  x.dirty=(uint64_t(rand32())<<32)|(rand32()&~1U)|((t>>13)&1U);
  Dev y=x;y.aperturePtr=y.temp;
  AInit(&x);BInit(&y);
  auto check=[&]{
    assert(!x.current&&!y.current&&x.dirty==y.dirty);
    assert(!memcmp(x.pages,y.pages,sizeof(x.pages)));
    assert(x.fence==y.fence && x.writes==y.writes);
  };
  assert(!x.dirty && !y.dirty);check();saved+=x.flush-y.flush;
  x.cpu[1]=y.cpu[1]=h[rand32()>>29];
  x.dirty=y.dirty=t&1;
  ASlot(&x);BSlot(&y);check();
 }
 assert(ctx2Stats[AsusCtx2::Changed]==3072);assert(saved==3072 && saved==ctx2Stats[AsusCtx2::Target]);
 printf("65536 paired init+slot runs PASS; targeted=%u full=%u\\n",saved,65536-saved);
}
'''
Path('replay.cpp').write_text(m)
