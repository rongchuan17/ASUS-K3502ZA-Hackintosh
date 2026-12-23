#pragma once
#include <stdint.h>

// Cold path only. Addresses are identity values. Never dereference a saved
// object, synthesize progress, retire work, alter masks or write an EL slot.
namespace ASUSCcsRecovery {
constexpr uint64_t Window = 10000000000ULL;
struct Sample {
    uint64_t machine, scheduler, cs, ring, progress, head, tail, retired;
    uint32_t index, sent, done, bank, csb, bindings;
    uint8_t flag, paused;
};
inline bool same(const Sample &a, const Sample &b) {
    return a.machine==b.machine && a.scheduler==b.scheduler && a.cs==b.cs &&
        a.ring==b.ring && a.progress==b.progress && a.head==b.head && a.tail==b.tail &&
        a.retired==b.retired && a.index==b.index && a.sent==b.sent && a.done==b.done &&
        a.bank==b.bank && a.csb==b.csb && a.bindings==b.bindings &&
        a.flag==b.flag && a.paused==b.paused;
}
template<class Stamp,class Read>
inline bool sample(const Stamp &s,uint32_t i,uint64_t vt,Read read,Sample &out) {
    out={};
    if (i<24 || i>=32 || i>=s.count || (s.valid&15)!=15 || !s.machine ||
        !s.accelerator || !s.scheduler || !vt || s.schedulerVtable!=vt ||
        ((s.flags>>23)&7)!=5 || (s.flags&0x18020) ||
        (i>=s.displayMin && i<=s.displayMax) || int32_t(s.submitted-s.returned)<=0) return false;
    uint64_t desc=0, slots[4]={}, work=0, wait=0, engines=0, acc=0;
    uint8_t type=0xff;
    out.machine=s.machine; out.scheduler=s.scheduler;
    out.index=i; out.sent=s.submitted; out.done=s.returned;
    // 37fa5, 3a316, 3a210, 3bacd. Both banks must be entirely empty.
    if (!read(s.scheduler,0x10,acc) || acc!=s.accelerator ||
        !read(acc,0x1300,engines) || !(engines&2) ||
        !read(s.scheduler,0xca8,out.cs) || !out.cs ||
        !read(out.cs,0x28,desc) || !desc || !read(desc,0,type) || type!=1 ||
        !read(out.cs,0x50,out.bank) || out.bank>1 ||
        !read(out.cs,0x30,slots) || slots[0] || slots[1] || slots[2] || slots[3] ||
        !read(out.cs,0x1c00,out.paused) || out.paused ||
        !read(out.cs,0x1c3c,out.flag) || out.flag>1 ||
        !read(out.cs,0x1c40,out.progress) || !read(out.cs,0x1c04,out.csb) ||
        !read(out.cs,0x3c0,wait) || ((wait>>i)&1) ||
        !read(out.cs,0x240,work) || !read(out.cs,0x280+4*i,out.bindings) ||
        bool((work>>i)&1)!=bool(out.bindings) ||
        !read(s.scheduler,0xaa0+8*i,out.ring)) return false;
    // A confirmed null entry is distinct from a failed read. Never kick a
    // detached or inconsistent binding. 4000 is the reclaim cursor, not 4040.
    if (!out.ring) return !out.bindings;
    return read(out.ring,0x4000,out.retired) && out.retired<512 &&
           read(out.ring,0x4040,out.head) && out.head<512 &&
           read(out.ring,0x4048,out.tail) && out.tail<512;
}
inline bool runnable(const Sample &s) {
    return s.ring && s.bindings && s.flag && !s.paused && s.head!=s.tail;
}
struct Proof {
    Sample state;
    uint64_t reset, last;
    uint32_t misses, reused;
};
inline bool recent(uint64_t time,uint64_t from) {
    return from && time>=from && time-from<=Window;
}
template<class Record>
inline bool emptyNative(const Record &r,const Sample &s) {
    const auto &a=r.active;
    return !r.result && r.before.reserved==1 && r.after.reserved==1 &&
        r.activeCalls==1 && (a.valid&3)==3 && a.engine==1 && a.descriptorEngine==1 &&
        a.scheduler==s.scheduler && a.streamer==s.cs && a.current==s.bank &&
        a.progress==s.progress && !a.first.object && !a.second.object &&
        !a.slots[0] && !a.slots[1] && !a.slots[2] && !a.slots[3];
}
// Single writer: the existing timeout owner. Each real miss must include the
// native, paused getActiveContexts observation, in addition to the two reads.
inline void observe(Proof &p,uint64_t reset,uint64_t start,uint64_t end,
                    const Sample &s,bool verified) {
    if (!verified || !reset || end<start) { p={}; return; }
    if (p.reset==reset && recent(start,p.last) && same(p.state,s)) {
        p.last=end; p.misses=2; p.reused=0;
    } else if (recent(start,reset)) p={s,reset,end,1,0};
    else p={};
}
template<class Recheck>
inline bool duplicate(Proof &p,uint64_t reset,uint64_t time,const Sample &s,Recheck check) {
    if (!reset || p.reset!=reset || p.misses!=2 || p.reused>=32 || !recent(time,p.last) ||
        !same(p.state,s) || !check()) return false;
    // Bound reuse even if the hardware changes without a visible software delta.
    ++p.reused; p.last=time;
    return true;
}
}
