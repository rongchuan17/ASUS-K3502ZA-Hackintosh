#ifndef ASUS_BCS_NOTIFY_POLICY_HPP
#define ASUS_BCS_NOTIFY_POLICY_HPP
#include <stdint.h>

namespace ASUSBcsNotifyPolicy {
// A startup-only experiment. Never insert across the ring end or without
// space for the original five DWORD stamp, one interrupt, report and padding.
static inline bool spaceSafe(uint32_t tail,uint32_t ringBytes,uint32_t freeBytes) {
    return ringBytes>=32 && ringBytes<=0x100000 && !(tail&3) &&
           tail<=ringBytes-32 && freeBytes>=32 && freeBytes<=ringBytes;
}
static inline bool matches(const uint32_t *packet,uint32_t stamp,uint64_t destination) {
    return packet && packet[0]==0x13004103 &&
           packet[1]==static_cast<uint32_t>(destination) &&
           packet[2]==static_cast<uint32_t>(destination>>32) &&
           packet[3]==stamp && packet[4]==0;
}
constexpr uint32_t userInterrupt=0x01000000;
constexpr uint32_t withoutNotify=0x13004003;
}
#endif
