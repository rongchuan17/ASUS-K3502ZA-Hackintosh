#pragma once
#include <stdint.h>
// Optional CUSTOM idle leak reclamation only. Core/native ForceWake retains
// its existing protocol. The caller holds an admission lease and the native
// Apple FW lock until completion. This helper never requests fallback bit15.
namespace FwIdleRelease {
enum Result { Acknowledged,TimedOut,Cancelled };
template<class Runtime> Result wait(Runtime &rt,uint32_t ack,uint32_t timeoutMs){
    // Caller already wrote context1 clear under the FW reference lock. Never
    // repeat that write here: a subsequent native get could own context1.
    (void)rt.read(ack);       // posting read; not proof of hardware ACK clear
    const auto deadline=rt.deadline(timeoutMs);
    while(rt.before(deadline)){
        if(rt.cancelled())return Cancelled;
        if(!(rt.read(ack)&2U))return Acknowledged;
    }
    return rt.cancelled()?Cancelled:TimedOut;
}
}
