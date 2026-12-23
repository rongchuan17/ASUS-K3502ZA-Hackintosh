#include "ASUSBcsVisibility.hpp"
#include <cassert>
#include <cstdio>
#include <cstring>
using namespace ASUSBcsVisibility;
alignas(4096) uint8_t buf[8192];
alignas(8) uint8_t acc[0x1250],cs[0x80],desc[64],el[16],ctx[128];
int calls,ticks,change;
template<class T>void put(uint8_t *p,T t){memcpy(p,&t,sizeof(t));}
bool xeKptr(uintptr_t p){return p!=0;}
namespace ASUSCsbSemWaitFix {void readFence(){asm volatile("lfence":::"memory");}}
void IODelay(int n){
 assert(n==1);
 if(++ticks==change){put(buf+0x48,Complete);put(buf+0x4c,0x60000u);}
}
uint64_t native(void *,uint32_t *out,uint32_t *idx){
 ++calls;
 if(out && idx && *idx==1){
   out[0]=ticks==change?24:0x888;
   out[1]=(ticks==change?12:6)<<5;
 }
 return 0x123456789abcdef0ULL;
}
#define FunctionCast(x,y) native
#include "ASUSWakeSourceTrace.hpp"
uint64_t mach_absolute_time(){static uint64_t v=0;return ++v;}
void absolutetime_to_nanoseconds(uint64_t t,uint64_t *ns){*ns=t;}
static void asusWakeSourceEvent(uint32_t event, uint32_t engine, uint32_t a=0,
                                uint32_t b=0, uint32_t c=0, uint32_t d=0) {
    const bool global = __atomic_load_n(&ASUSWakeSourceTrace::published,__ATOMIC_ACQUIRE) &&
                        !__atomic_load_n(&ASUSWakeSourceTrace::buffer.frozen,__ATOMIC_ACQUIRE);
    const bool recent = engine==2 && __atomic_load_n(&ASUSWakeSourceTrace::bcsRecentPublished,__ATOMIC_ACQUIRE) &&
                        !__atomic_load_n(&ASUSWakeSourceTrace::bcsRecent.frozen,__ATOMIC_ACQUIRE);
    if (!global && !recent) return;
    uint64_t ns=0; absolutetime_to_nanoseconds(mach_absolute_time(),&ns);
    if (global) ASUSWakeSourceTrace::buffer.append(event,ns,engine,a,b,c,d);
    if (recent) ASUSWakeSourceTrace::bcsRecent.append(event,ns,engine,a,b,c,d);
}

static uint64_t xeCsbDetail(void *that, uint32_t *out, uint32_t *idxp) {
    ASUSBcsVisibility::Probe probe{};
    uint8_t *page=nullptr;
	auto *cs = static_cast<uint8_t *>(that);
	uint32_t idx = idxp ? *idxp : 0xff, lo = 0, hi = 0;
	auto *acc = *reinterpret_cast<uint8_t **>(cs + 0x10);
	if (acc && idx < 6) {
		uint8_t *raw = nullptr;
		if (static_cast<int8_t>(acc[0x1190]) < 0) {
			auto *base = *reinterpret_cast<uint8_t **>(acc + 0x1240);
			auto *c28 = *reinterpret_cast<uint8_t **>(cs + 0x28);
			if (base && c28) {
                uint32_t offset;
                __builtin_memcpy(&offset,c28+0x29,sizeof(offset));
                raw=base+offset+idx*8;
            }
		} else {
			auto *b68 = *reinterpret_cast<uint8_t **>(cs + 0x68);
			if (b68) {
                raw = b68 + 0x40 + idx * 8;
                auto *desc=*reinterpret_cast<uint8_t **>(cs+0x28);
                if(xeKptr((uintptr_t)b68) && !((uintptr_t)b68&4095) &&
                   xeKptr((uintptr_t)desc) && desc[0]==2)page=b68;
            }
		}
		if (raw) {
			ASUSCsbSemWaitFix::readFence();
			if(page){
                // Only aligned BCS HWS. MMIO must retain two 32-bit reads.
                uint64_t value;
                asm volatile("movq (%1),%0" : "=r"(value) : "r"(raw) : "memory");
                lo=uint32_t(value);
                hi=uint32_t(value>>32);
            }else{
                lo = reinterpret_cast<volatile uint32_t *>(raw)[0];
                hi = reinterpret_cast<volatile uint32_t *>(raw)[1];
            }
		}
	}
	if(page){
        auto pair=[&](unsigned slot){
            uint64_t value;
            asm volatile("movq (%1),%0" : "=r"(value) : "r"(page+0x40+8*slot) : "memory");
            return value;
        };
        auto ptr=[&](){
            ASUSCsbSemWaitFix::readFence();
            return *reinterpret_cast<volatile uint32_t *>(page+0xbc);
        };
        auto active=[&]()->uint32_t{
            const auto bank=*reinterpret_cast<volatile uint32_t *>(cs+0x50);
            if(bank>1 || *reinterpret_cast<uint8_t *volatile *>(cs+0x30+(1-bank)*16))return 0;
            auto *el=*reinterpret_cast<uint8_t *volatile *>(cs+0x30+bank*16);
            if(!xeKptr((uintptr_t)el))return 0;
            auto *ctx=*reinterpret_cast<uint8_t *volatile *>(el);
            if(!xeKptr((uintptr_t)ctx))return 0;
            return *reinterpret_cast<volatile uint32_t *>(ctx+0x7c);
        };
        auto refresh=[&](){asm volatile("clflush (%0); mfence"::"r"(page+0x40):"memory");};
        probe=ASUSBcsVisibility::inspect(idx,lo,hi,pair,ptr,active,refresh,[](){IODelay(1);});
        if(probe.reason){
            probe.before=ptr();
            if(probe.reason==ASUSBcsVisibility::Stable && probe.before!=idx)
                probe.reason=ASUSBcsVisibility::Moved;
        }
    }
    uint64_t r = FunctionCast(xeCsbDetail, gOrgCsbDetail)(that, out, idxp);
    if(probe.reason){
        ASUSCsbSemWaitFix::readFence();
        probe.after=*reinterpret_cast<volatile uint32_t *>(page+0xbc);
        ASUSBcsVisibility::record(probe,out);
        // Emit only after native decode. Group by token even across nested callbacks.
        static uint32_t serial=0;
        const uint32_t token=__atomic_add_fetch(&serial,1u,__ATOMIC_RELAXED);
        const uint32_t flags=idx | (probe.reason<<4) | (probe.polls<<8) |
            (probe.refreshed<<12) | (out?0x2000u:0u) | (probe.incoming<<16);
        asusWakeSourceEvent(5080,2,token,probe.entry,probe.before,probe.after);
        asusWakeSourceEvent(5081,2,token,flags,probe.lo,probe.hi);
        asusWakeSourceEvent(5082,2,token,probe.lastLo,probe.lastHi,out?out[0]:0);
        asusWakeSourceEvent(5083,2,token,out?out[1]:0,flags,probe.after);
    }
    return r;
}

int main(){
 using namespace ASUSWakeSourceTrace;
 published=bcsRecentPublished=true;
 for(int k=0;k<4094;++k)asusWakeSourceEvent(5070,2);
 for(int t=0;t<=12;t++){
  stats={};ticks=calls=0;change=t==0?3:9;
  put(cs+0x10,acc);put(cs+0x28,desc);put(cs+0x68,buf+(t==1?8:0));
  put(cs+0x30,el);put(cs+0x40,t==2?el:nullptr);put(el,ctx);put(ctx+0x7c,t==3?6u:12u);
  put(cs+0x50,t==4?2u:0u);desc[0]=t==5?0:t==6?1:2;
  acc[0x1190]=t==7?0x80:0;put(acc+0x1240,buf);put(desc+0x29,0x40u);
  put(buf+0x40,0x60019u);put(buf+0x44,Idle);put(buf+0x48,Wait);put(buf+0x4c,0x30004u);
  put(buf+0xbc,t==8?17u:1u);
  uint32_t i=t==9?6:1,out[2]={};
  auto n=buffer.next;
  auto ret=xeCsbDetail(cs,t==10?nullptr:out,t==11?nullptr:&i);
  assert(buffer.next==n+4*stats.count && bcsRecent.next==buffer.next);
  assert(ret==0x123456789abcdef0ULL && calls==1 && i==(t==9?6u:1u));
  if(t==0)assert(stats.confirmed==1 && stats.first.polls==3 && stats.first.before==1 && stats.first.after==1);
  else if(t==2||t==3||t==4)assert(stats.active==1 && !ticks);
  else if(t==8)assert(stats.pointer==1 && stats.first.entry==17 && !ticks);
  else if(t==10||t>=12)assert(stats.expired==1 && ticks==8 && !stats.confirmed);
  else assert(!stats.count && !ticks);
 }
 buffer.freeze(6000,33,100,99);freezeBcsRecent(6000,33,100,99);
 const auto n=buffer.next;
 asusWakeSourceEvent(5080,2,123);
 assert(buffer.next==n && bcsRecent.next==n);
 auto save=[](const char *name,auto &b){
    FILE *f=fopen(name,"wb");assert(f);
    assert(fwrite(&b,sizeof(b),1,f)==1);fclose(f);
 };
 save("证据/mock-global.bin",buffer);save("证据/mock-recent.bin",bcsRecent);
 puts("13 wrapper runs, one native stub each, CPU buffer only");
}
