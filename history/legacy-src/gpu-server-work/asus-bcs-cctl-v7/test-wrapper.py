from pathlib import Path
import subprocess
r=Path(__file__).resolve().parent
s=(r/'source/src/NootedGreen/kern_gen11.cpp').read_text()
wrapper=s[s.index('static mach_vm_address_t gOrgBcsCctlWriteBuffer=0;'):s.index('static uint64_t xeRbWriteStamp(')]
head='''#include <cstdint>
#include <cstring>
#include <cassert>
#include <cstdio>
#include "ASUSBcsCctlPolicy.hpp"
using mach_vm_address_t=uintptr_t;
static bool gAsusBcsReady=true,gAsusBcsSubmitFrozen=false;
// Host fixtures cannot use kernel addresses; the production pointer check is
// independently reviewed in the kernel build assembly.
static bool xeKptr(uint64_t p) {return p!=0;}
static unsigned events[3], calls;static uint32_t seen[3];static bool nativeReturn=true;
static void asusBcsSubmitEvent(uint32_t e,uint32_t,uint32_t,uint32_t){assert(e>=95&&e<=97);events[e-95]++;}
static bool nativeCopy(void *p,uint32_t *words,uint32_t n) {
 calls++;assert(n==3);memcpy(seen,words,12);auto *b=static_cast<uint8_t *>(p);*reinterpret_cast<uint32_t *>(b+0x64)+=12;return nativeReturn;
}
'''
tail='''
int main(){
 alignas(8) uint8_t ring[0x100]={},ctx[0x100]={},acc[0x1200]={};
 uint32_t words[]={0x11000001,0x22204,0x525};
 auto reset=[&](){memset(ring,0,sizeof(ring));memset(ctx,0,sizeof(ctx));memset(acc,0,sizeof(acc));
  ring[0x40]=2;*reinterpret_cast<uint32_t *>(ring+0x38)=32;
  *reinterpret_cast<void **>(ring+0x20)=ctx;*reinterpret_cast<void **>(ring+0x10)=acc;
  ctx[0x6c]=2;*reinterpret_cast<uint32_t *>(ctx+0x7c)=6;
  *reinterpret_cast<uint32_t *>(acc+0x1190)=5u<<23;
  *reinterpret_cast<uint32_t *>(ring+0x64)=0x5c;
  *reinterpret_cast<uint32_t *>(ring+0x8c)=0x8000;*reinterpret_cast<uint32_t *>(ring+0x88)=0x7000;
  calls=0;memset(events,0,sizeof(events));gAsusBcsCctlApplied=false;gAsusBcsReady=true;gAsusBcsSubmitFrozen=false;
  nativeReturn=true;gOrgBcsCctlWriteBuffer=reinterpret_cast<uintptr_t>(nativeCopy);
 };
 reset();assert(xeBcsCctlWriteBuffer(ring,words,3));assert(calls==1&&seen[2]==0x424&&words[2]==0x525);
 assert(events[0]==1&&events[1]==1&&events[2]==0);assert(*reinterpret_cast<uint32_t *>(ring+0x64)==0x68);
 xeBcsCctlWriteBuffer(ring,words,3);assert(calls==2&&seen[2]==0x525&&events[0]==1);
 for(unsigned test=0;test<10;test++){
  reset();switch(test){
   case 0:ring[0x40]=0;break;case 1:ctx[0x6c]=0;break;
   case 2:*reinterpret_cast<uint32_t *>(ctx+0x7c)=7;break;
   case 3:*reinterpret_cast<uint32_t *>(acc+0x1190)=4u<<23;break;
   case 4:ring[0x6d]=1;break;case 5:ring[0x6e]=1;break;
   case 6:*reinterpret_cast<uint32_t *>(ring+0x64)=0x60;break;
   case 7:gAsusBcsReady=false;break;case 8:gAsusBcsSubmitFrozen=true;break;
   case 9:*reinterpret_cast<uint32_t *>(ring+0x38)=8;break;
  }
  assert(xeBcsCctlWriteBuffer(ring,words,3));assert(calls==1&&seen[2]==0x525&&!gAsusBcsCctlApplied);
 }
 reset();nativeReturn=false;assert(!xeBcsCctlWriteBuffer(ring,words,3));assert(calls==1&&events[0]==1&&events[1]==1);
 puts("actual wrapper: native call once, original input unchanged, once-only scope, guard pass-through, return preservation: PASS");
}
'''
p=Path('/private/tmp/asus-bcs-cctl-wrapper.cpp');p.write_text(head+wrapper+tail)
subprocess.run(['clang++','-std=c++17','-I'+str(r/'source/src/NootedGreen'),str(p),'-o','/private/tmp/asus-bcs-cctl-wrapper'],check=True)
subprocess.run(['/private/tmp/asus-bcs-cctl-wrapper'],check=True)
