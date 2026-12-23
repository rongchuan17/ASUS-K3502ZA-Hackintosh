#include "source/src/NootedGreen/ASUSBcsCctlPolicy.hpp"
#include <cassert>
#include <cstdint>
#include <cstdio>
int main() {
 using namespace ASUSBcsCctlPolicy;
 uint32_t packet[]={0x11000001,0x22204,0x525};
 assert(matches(packet,3));
 for (unsigned word=0;word<3;word++) for(unsigned bit=0;bit<32;bit++) {
  packet[word]^=1u<<bit;assert(!matches(packet,3));packet[word]^=1u<<bit;
 }
 assert(!matches(nullptr,3));assert(!matches(packet,0));assert(!matches(packet,2));assert(!matches(packet,4));
 assert(normalized==0x424 && (original^normalized)==0x101);
 assert(((normalized>>1)&63)==18 && ((normalized>>9)&63)==2);
 assert((original&~0x101u)==(normalized&~0x101u));
 for(uint32_t tail=0;tail<0x8000;tail++) assert(positionSafe(tail,0x8000,12)==(tail==0x5c));
 assert(!positionSafe(0x5c,0x40,12));assert(!positionSafe(0x5c,0x8001,12));
 assert(!positionSafe(0x5c,0x200000,12));assert(!positionSafe(0x5c,0x8000,11));
 assert(!positionSafe(0x5c,0x8000,0x8001));assert(!positionSafe(UINT32_MAX,0x8000,12));
 puts("exact packet corruption rejection, unchanged indices/nonreserved bits, position/capacity guards: PASS");
}
