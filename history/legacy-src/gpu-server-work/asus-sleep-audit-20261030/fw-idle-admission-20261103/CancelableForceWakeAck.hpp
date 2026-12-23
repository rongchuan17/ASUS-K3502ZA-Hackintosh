#pragma once
#include <stdint.h>

// Pure protocol for a CUSTOM idle-drop worker only. Caller holds a hardware
// admission lease until this function returns, including fallback cleanup.
// Runtime is fixed mapped direct MMIO, bounded clock/delay and cancellation.
// No native FW references, locks or ownership transitions are implemented here.
namespace CancelableForceWakeAck {
enum Result { Ready,TimedOut,Cancelled };
template<class Runtime> Result poll(Runtime &rt,uint32_t reg,uint32_t val,uint32_t mask,uint32_t ms){
    const auto deadline=rt.deadline(ms);
    while(rt.before(deadline)){
        if(rt.cancelled())return Cancelled;
        if((rt.read(reg)&mask)==val)return Ready;
    }
    return rt.cancelled()?Cancelled:TimedOut;
}
template<class Runtime> Result wait(Runtime &rt,uint32_t req,uint32_t ack,uint32_t value,uint32_t mask,
                                  uint32_t fallback,uint32_t timeout){
    auto result=poll(rt,ack,value,mask,timeout);
    if(result!=TimedOut)return result;
    bool matched=false;
    for(unsigned pass=1;pass<=10;++pass){
        result=poll(rt,ack,0,fallback,timeout);
        if(result==Cancelled)return Cancelled;
        if(rt.cancelled())return Cancelled;
        rt.write(req,(fallback<<16)|fallback);
        // Once fallback is requested it must be cleared even on cancellation.
        // The outer lease remains active until this paired clear has completed.
        rt.delay(10*pass);
        result=poll(rt,ack,fallback,fallback,timeout);
        if(result!=Cancelled&&!rt.cancelled())matched=(rt.read(ack)&mask)==value;
        rt.write(req,fallback<<16);
        if(result==Cancelled||rt.cancelled())return Cancelled;
        if(matched)return Ready;
    }
    return poll(rt,ack,value,mask,timeout);
}
}
