#ifndef ASUS_BCS_CCTL_POLICY_HPP
#define ASUS_BCS_CCTL_POLICY_HPP
#include <stdint.h>
namespace ASUSBcsCctlPolicy {
constexpr uint32_t original=0x525;
constexpr uint32_t normalized=original&~0x101u;
static_assert(((original>>1)&63)==((normalized>>1)&63),"source index preserved");
static_assert(((original>>9)&63)==((normalized>>9)&63),"destination index preserved");
static inline bool matches(const uint32_t *words,uint32_t count) {
    return words && count==3 && words[0]==0x11000001 && words[1]==0x22204 && words[2]==original;
}
static inline bool positionSafe(uint32_t tail,uint32_t bytes,uint32_t freeBytes) {
    return tail==0x5c && bytes>=0x68 && bytes<=0x100000 &&
           !(bytes&(bytes-1)) && freeBytes>=12 && freeBytes<=bytes;
}
}
#endif
