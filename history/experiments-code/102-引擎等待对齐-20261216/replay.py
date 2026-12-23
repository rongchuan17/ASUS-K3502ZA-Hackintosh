from pathlib import Path
old=next(Path('..').glob('87-*/候选/q1/source/kern_gen11.cpp')).read_text()
new=Path('候选/q2/source/kern_gen11.cpp').read_text()
m=next(Path('..').glob('79-*/model.cpp')).read_text().split('#include "versions.h"')[0].replace('[128]','[1024]')
m=m.replace('return flags&1?0:5','return flags&1?0:1').replace('current=regs[0]>>1','current=regs[1]-33')
m=m.replace('struct Dev{','''#include "AsusSlot1.hpp"
#include "AsusCtx2.hpp"
static uint32_t epochNow=5,gRecResets=0;
namespace ASUSWakeEpochTrace {uint32_t currentEpochValue(){return epochNow;}}
struct Dev{
 uint32_t cpu[3][1024]{};
 uint64_t dirty[3]{};
 int changes=0;
 uint64_t mmioLength(){return 0x1000000;}
 void sync(int i){
  for(unsigned j=0;j<64;j++)if(dirty[i]&(1ULL<<j))memcpy(&pages[i][j*16],&cpu[i][j*16],64);
  dirty[i]=0;
 }
 void all(){assert(!current);sync(1);sync(2);++flush;}
''')
m+=old[old.index('struct AsusCtxPhase'):old.index('#include "AsusCtx2.hpp"')]
m+='''
static Dev *dev;
static uint64_t q2Failure[3]={}; static uint64_t slot2Stats[9]={}; static uint64_t slot1Stats[AsusSlot1::Count],slotProof;
static uint64_t base=0xffff800000000000ULL,limit=base+(1ULL<<39);
int valid(uint32_t p){assert(p==0x2300000);return !(dev->flags&8);}
uint32_t simFind(void*,uint64_t va){assert(va==base+0x2300000000ULL);return dev->flags&16?0:0x2300000;}
void simFlush(uint64_t pa,unsigned len,int phys){
 assert(pa==0x2300000000ULL&&phys==1&&len==4096&&!dev->current);
 dev->sync(2);
 if(dev->flags&128)epochNow++;
}
void *kp=&base;
uintptr_t slotValid=(uintptr_t)&valid,slotBase=(uintptr_t)&base,slotLimit=(uintptr_t)&limit,slotFlush=(uintptr_t)&simFlush,gKernelPmap=(uintptr_t)&kp,gPmapFindPhys=(uintptr_t)&simFind;
AsusCtx2::Result tryCtx2(Dev *d,uint32_t i,uint64_t &exp){
 assert(i==0x41);exp=0x2200000003ULL;
 if(gRecResets||d->flags&32)return AsusCtx2::Guard;
 if(((d->dirty[1]&1?d->cpu[1][1]:d->pages[1][1])&0x1f801000)!=0x11001000)return AsusCtx2::Header;
 d->sync(1);return AsusCtx2::Target;
}
'''
for name,s in [('A',old),('B',new)]:
 i=s.index('uint32_t lrcaGpuVa =',s.index('void *Gen11::IGHardwareContextwithOptions('))
 t=s[s.index('\n',i):s.index('\n}',i)].replace('return ctx;','return;').replace('asm volatile("wbinvd" ::: "memory");','cb->all();').replace('asm volatile("sfence" ::: "memory");','++cb->fence;')
 assert 'asm ' not in t
 m+='void '+name+'(Dev*cb){auto *ctx=cb;uint32_t lrcaGpuVa=0x40000;'+t+'\n}\n'
m+=Path('main.cpp').read_text()
Path('replay.cpp').write_text(m)
