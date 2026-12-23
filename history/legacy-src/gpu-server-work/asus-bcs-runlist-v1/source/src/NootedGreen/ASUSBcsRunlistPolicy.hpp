#ifndef ASUS_BCS_RUNLIST_POLICY_HPP
#define ASUS_BCS_RUNLIST_POLICY_HPP
#include <stdint.h>
namespace ASUSBcsRunlistPolicy {
enum Decision : uint32_t { Apply=1, WrongScheduler=2, NoWakeAck=3,
    InvalidRead=4, AlreadyEnabled=5, UnknownMode=6, RingNotStopped=7 };
// 仅针对已观测的零模式、停用且排空的BCS；不在活动队列上切换模式。
inline Decision decide(uint32_t scheduler, uint32_t ack, uint32_t mode,
                       uint32_t control, uint32_t head, uint32_t tail) {
    if (scheduler!=5) return WrongScheduler;
    if (ack==0xffffffffu || !(ack & 8u)) return NoWakeAck;
    if (mode==0xffffffffu || control==0xffffffffu ||
        head==0xffffffffu || tail==0xffffffffu) return InvalidRead;
    if (mode & 0x8000u) return AlreadyEnabled;
    if (mode!=0) return UnknownMode;
    if (control!=0 || head!=tail) return RingNotStopped;
    return Apply;
}
constexpr uint32_t MaskedEnable = 0x80008000u;
}
#endif
