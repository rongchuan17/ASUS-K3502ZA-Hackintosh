#ifndef ASUS_CCS_RESTORE_CHECK_HPP
#define ASUS_CCS_RESTORE_CHECK_HPP
#include <stdint.h>
namespace ASUSCcsRestoreCheck {
// Only called for RCS resetting its CCS sibling, before the existing scheduler replay.
// Never use another boot's address, write over a nonzero readback, or retry work.
enum Result : uint32_t {
    NotChecked=0, Match=1, Delayed=2, Repaired=3, StillZero=4,
    Mismatch=5, Invalid=6, Unqualified=7, RetryMismatch=8, RetryInvalid=9
};
inline bool validMode(uint32_t value,uint32_t expected) {
    return value != UINT32_MAX && (value & 1u) == expected;
}
template<class Read, class Write>
inline Result check(uint32_t snapshot, uint32_t target, uint32_t first,
                    bool masked, bool confirmed, bool enabled,
                    Read read, Write write) {
    if (!snapshot || snapshot==UINT32_MAX || snapshot!=target || masked ||
        (snapshot & 0xfffu) || !confirmed || !enabled) return Unqualified;
    if (first==target) return Match;
    if (first==UINT32_MAX) return Invalid;
    if (first) return Mismatch;
    const uint32_t second=read();
    if (second==target) return Delayed;
    if (second==UINT32_MAX) return Invalid;
    if (second) return Mismatch;
    write(target);
    const uint32_t last=read();
    if (last==target) return Repaired;
    if (last==UINT32_MAX) return RetryInvalid;
    return last?RetryMismatch:StillZero;
}
}
#endif
