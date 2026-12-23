#pragma once
#include <stdint.h>
namespace ASUSBcsVisibility {
constexpr uint32_t Idle=0x3ff8000, Wait=Idle+28, Complete=Idle+24;
enum Reason : uint32_t { Ignore, Pointer, Active, Moved, Expired, Stable };
struct Probe {
    uint32_t reason, slot, entry, before, after, incoming, lo, hi, lastLo, lastHi,
             polls, refreshed, nativeType, nativeId;
};
struct Stats {
    uint32_t count, stable, expired, moved, pointer, active, confirmed, state;
    Probe first;
};
static Stats stats{};
inline bool shape(uint32_t a,uint32_t b) {
    return (a==Wait || a==Complete) && b>=0x8000 && b<Idle && !(b&0x7ffb);
}
// Observe only. No pointer write, software head rewind or fabricated completion.
template<class Pair,class Ptr,class Current,class Refresh,class Delay>
inline Probe inspect(uint32_t i,uint32_t lo,uint32_t hi,Pair pair,Ptr ptr,Current current,
                     Refresh refresh,Delay delay) {
    Probe p{};
    if(i>=6 || !shape(lo,hi))return p;
    const unsigned prev=(i+5)%6;
    const uint64_t start=pair(prev);
    const uint32_t a=uint32_t(start);
    if(start>>32!=Idle || a<0x8000 || a>=Idle || (a&32767)!=25)return p;
    const unsigned id=a>>15;
    if(id==(hi>>15) && !((lo^hi)&4))return p;
    p.slot=i; p.incoming=id; p.lo=p.lastLo=lo; p.hi=p.lastHi=hi;
    p.entry=p.before=ptr();
    if(p.entry!=i){p.reason=Pointer;return p;}
    if(current()!=id){p.reason=Active;return p;}
    auto valid=[&](){
        p.before=ptr();
        return p.before==i && pair(prev)==start && current()==id;
    };
    p.reason=Moved;
    if(!valid())return p;
    refresh();p.refreshed=1;
    for(unsigned n=0;n<=8;n++){
        if(n)delay();
        p.polls=n;
        const uint64_t v=pair(i);
        p.lastLo=uint32_t(v);p.lastHi=v>>32;
        const unsigned seen=p.lastHi>>15;
        if(!valid() || !shape(p.lastLo,p.lastHi) || (seen!=id && seen!=(hi>>15)))return p;
        if(seen==id && !((p.lastLo^p.lastHi)&4)){
            if(pair(i)==v && valid())p.reason=Stable;
            return p;
        }
    }
    p.reason=Expired;
    return p;
}
inline void record(Probe p,const uint32_t *out){
    if(!p.reason)return;
    if(out){p.nativeType=out[0];p.nativeId=(out[1]>>5)&2047;}
    auto bump=[](uint32_t &v){__atomic_fetch_add(&v,1u,__ATOMIC_RELAXED);};
    bump(stats.count);
    if(p.reason==Stable){
        bump(stats.stable);
        if(p.nativeId==p.incoming && p.nativeType==(p.lastLo==Wait?0x888u:24u))bump(stats.confirmed);
    }else if(p.reason==Expired)bump(stats.expired);
    else if(p.reason==Pointer)bump(stats.pointer);
    else if(p.reason==Active)bump(stats.active);
    else bump(stats.moved);
    uint32_t zero=0;
    if(__atomic_compare_exchange_n(&stats.state,&zero,1u,false,__ATOMIC_RELAXED,__ATOMIC_RELAXED)){
        stats.first=p;
        __atomic_store_n(&stats.state,2u,__ATOMIC_RELEASE);
    }
}
}
