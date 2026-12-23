#pragma once
#include <stdint.h>
#include "ASUSSharedResetOrder.hpp"

// RCS reset only. Never use a captured pointer to call or modify anything.
// The GPR1 low seven flags and CCS-primary stage retain their original use.
namespace ASUSCcsReplayOrigin {
struct Item {
    uint64_t ctx;
    uint32_t tail, aux;
    uint64_t retire;
    uint32_t stamp, flags;
};
static_assert(sizeof(Item)==32,"TGL work item");
struct Sample {
    Item item;
    uint64_t sched, machine, queue, channel, ring, image;
    uint32_t index, sent, done, head, tail, queued, bindings;
    bool work, wait, empty;
};
constexpr uint32_t Tag=0xa0000000u, BeforeReplay=1u<<23, AfterReplay=1u<<24;
template<class Stream,class Read>
static bool sample(uint64_t acc,const Stream &s,uint32_t bank,Read read,Sample &o) {
    if (bank>1 || s.valid!=1 || !s.streamer) return false;
    uint64_t back=0,cs=0,slots[4]={},q[8]={},progress=0,desc=0;
    uint32_t count=0,live=0;
    uint8_t kind=0,flag=0;
    if (!read(acc,0x380,o.machine) || !o.machine || !read(o.machine,0x10,back) || back!=acc ||
        !read(o.machine,0x30,count) || count<32 || count>64 ||
        !read(acc,0x1250,o.sched) || !o.sched || !read(o.sched,0x10,back) || back!=acc ||
        !read(o.sched,0xca8,cs) || cs!=s.streamer || !read(cs,0x20,back) || back!=o.sched ||
        !read(cs,0x28,desc) || !desc || !read(desc,0,kind) || kind!=1 ||
        !read(cs,0x50,live) || live!=s.currentBank || !read(cs,0x1c3c,flag) || flag!=s.flag1c3c ||
        !read(cs,0x1c40,progress) || progress!=s.progress || !read(cs,0x30,slots) ||
        !read(o.sched,0xaa0+24*8,q)) return false;
    for (unsigned k=0;k<4;k++) if (slots[k]!=s.slots[k] || (k!=2*bank && slots[k])) return false;
    // 3a3c0..3a3ee. Locate the live slot in exactly one CCS queue before
    // walking ctx -> channel -> ring. Never infer queue alignment from a page.
    const auto p=slots[2*bank];
    unsigned i=0;
    for (unsigned k=0;k<8;k++) if (q[k] && p>=q[k] && p-q[k]<0x4000) {
        if (i || (p-q[k])%sizeof(Item)) return false;
        i=24+k;
    }
    if (!i) return false;
    o.index=i; o.queue=q[i-24];
    uint64_t buf=0,len=0,array=0,hw=0,errors=0,work=0,wait=0,h=0,t=0;
    uint32_t index=0,img[4]={};
    if (!read(p,0,o.item) || !o.item.ctx || !read(o.item.ctx,0x6c,kind) || kind!=1 ||
        !read(o.item.ctx,0xb8,o.channel) || !o.channel || !read(o.channel,0x20,index) || index!=i ||
        !read(o.channel,0x130,o.ring) || !o.ring || !read(o.ring,0x38,index) || index!=i ||
        !read(o.item.ctx,0x98,buf) || !buf || !read(buf,0x20,len) || len<0x1400 || len>0x100000 ||
        !read(buf,0x38,o.image) || !o.image || (o.image&3) || !read(o.image,0x1010,img) ||
        img[0]!=0x1a034 || img[2]!=0x1a030 ||
        !read(o.machine,0x28,array) || !array || !read(array,i*8,hw) || !hw || !read(hw,0,o.done) ||
        !read(o.machine,0x104+i*24,o.sent) || !read(o.machine,0x98,errors) || !errors ||
        !read(errors,4*i,o.queued) || !read(cs,0x240,work) || !read(cs,0x3c0,wait) ||
        !read(cs,0x280+4*i,o.bindings) || !read(o.queue,0x4040,h) || h>=512 ||
        !read(o.queue,0x4048,t) || t>=512 || !read(cs,0x30+16*bank,back) || back!=p) return false;
    o.work=(work>>i)&1; o.wait=(wait>>i)&1; o.empty=h==t;
    o.head=img[1]&0x1ffffc; o.tail=img[3]&0x1ffffc;
    return true;
}
static bool matches(const Sample &a,const Sample &b) {
    return a.index==b.index && a.sched==b.sched && a.machine==b.machine && a.queue==b.queue &&
        a.channel==b.channel && a.ring==b.ring && a.image==b.image && a.item.ctx==b.item.ctx &&
        a.item.retire==b.item.retire && a.item.stamp==b.item.stamp;
}
template<class Record>
static void encode(Record &r,const Sample &a) {
    r.pad=a.item.stamp;
    r.flags=Tag | ((a.index-24)<<7) | ((a.item.flags&2u)<<9) |
        (uint32_t(a.item.stamp==a.sent)<<11) | (uint32_t(int32_t(a.sent-a.done)>0)<<12) |
        (uint32_t(int32_t(a.item.stamp-a.done)>0)<<13) | (uint32_t(a.queued==2)<<14) |
        (uint32_t(a.work)<<15) | (uint32_t(a.bindings!=0)<<16) | (uint32_t(a.wait)<<17) |
        (uint32_t(a.empty)<<18) | (uint32_t(a.head!=a.tail)<<19) |
        (uint32_t(a.tail!=0)<<20) | (uint32_t(a.tail==(a.item.tail&0x1ffffc))<<21) |
        (uint32_t(a.item.retire<512)<<22);
}
template<class Stream,class Read>
static uint32_t compare(uint64_t acc,const Stream &first,const Stream &s,const Sample &a,bool post,Read read) {
    const unsigned bank=first.currentBank;
    if (!ASUSSharedResetOrder::active(first) || s.streamer!=first.streamer || s.progress!=first.progress ||
        s.currentBank!=(bank^unsigned(post)) || s.flag1c3c!=unsigned(!post) ||
        s.slots[2*bank]!=first.slots[2*bank] || (post && s.csbHead!=7)) return 0;
    Sample b{};
    if (!sample(acc,s,bank,read,b) || !matches(a,b)) return 0;
    if (!post) return a.item.flags==b.item.flags && a.item.tail==b.item.tail && a.item.aux==b.item.aux &&
        a.sent==b.sent && a.done==b.done && a.queued==b.queued && a.head==b.head && a.tail==b.tail &&
        a.bindings==b.bindings && a.work==b.work && a.wait==b.wait && a.empty==b.empty ? BeforeReplay : 0;
    return AfterReplay | (uint32_t(!b.head && !b.tail)<<25) |
        (uint32_t(a.sent==b.sent && a.done==b.done)<<26) | (uint32_t(b.queued==2)<<27);
}
}
