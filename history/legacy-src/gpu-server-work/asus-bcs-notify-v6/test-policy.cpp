#include "source/src/NootedGreen/ASUSBcsNotifyPolicy.hpp"
#include <cassert>
#include <cstdint>
#include <cstdio>
int main() {
 using namespace ASUSBcsNotifyPolicy;
 const uint64_t addr=0x40001800;
 uint32_t packet[]={0x13004103,0x40001800,0,3,0};
 assert(matches(packet,3,addr));
 for(unsigned i=0;i<5;i++) {packet[i]^=1;assert(!matches(packet,3,addr));packet[i]^=1;}
 assert(!matches(nullptr,3,addr));assert(!matches(packet,4,addr));
 assert(spaceSafe(0xc0,0x8000,0x7000));
 assert(!spaceSafe(0x7fe4,0x8000,0x7000));
 assert(!spaceSafe(0xc0,0x8000,31));assert(!spaceSafe(0xc1,0x8000,4096));
 assert(!spaceSafe(UINT32_MAX,0x8000,4096));assert(!spaceSafe(0,16,4096));
 assert(!spaceSafe(0,0x8000,UINT32_MAX));
 // Exhaust both DWORD alignments: five native stamp DWORDs, one interrupt,
 // native report and optional native NOOP must fit the checked 32 bytes.
 for(uint32_t tail=0;tail<0x8000;tail+=4) if(spaceSafe(tail,0x8000,32)) {
  uint32_t end=(tail+20+4+4+7)&~7u;assert(end<=tail+32 && end<=0x8000);
 }
 assert((0x13004103u^withoutNotify)==0x100);
 assert((userInterrupt>>23)==2);
 puts("packet identity, failure guards, wrap/space limits, header delta and alignment: PASS");
}
