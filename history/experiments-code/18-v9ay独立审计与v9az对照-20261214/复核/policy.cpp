// clang++ -std=c++17 -I <kernel-v9ay/source> -fsanitize=address,undefined policy.cpp -o <tmp>/policy
#include <initializer_list>
#include "ASUSFwGracePolicy.hpp"
#include "ASUSRcsResetWa.hpp"
#include <cstdio>
#include <cassert>
using namespace ASUSFwGracePolicy;
int main(){
 constexpr uint64_t ms=1000000, g=15*ms;
 for (uint64_t period : {8333333ULL,16666667ULL}){
  State s{}; uint64_t timer=0;uint32_t drop=0,extra=0;uint64_t release=0;
  auto tick=[&](uint64_t t){while(timer && timer<=t){
    auto now=timer; onTimerTick(s,now,&drop,&timer);if(drop&2)release=now;
  }};
  auto submit=[&](uint8_t eng,uint64_t t){
    tick(t);uint32_t d=selectSubmitDomains(eng,true,false); uint64_t arm=0;
    auto need=beginSubmit(s,d,t,g,nullptr);if(need)finishWake(s,need,t,g,&extra);
    endSubmit(s,d,t,g,&drop,&arm);if(arm)timer=arm;
  };
  submit(3,0); uint64_t last=0;
  for(uint64_t t=period;t<=1000*ms;t+=period){submit(0,t);last=t;}
  tick(1000*ms);auto held=s.heldDom;tick(last+20*ms);
  printf("gap=%.6f ms, mask@1s=%u, media_release_ms=%.6f, final_mask=%u\n",period/1e6,held,release/1e6,s.heldDom);
  assert(release==(period>g?g:last+g) && s.heldDom==0);
 }
 State s{};auto need=beginSubmit(s,1,0,g,nullptr);flushNow(s);
 finishWake(s,need,ms,g,nullptr);endSubmit(s,1,ms,g,nullptr,nullptr);
 printf("begin -> flush -> finish -> end: mask=%u active=%u timer=%d\n",s.heldDom,s.activeSubmitters,s.timerArmed);
 for(unsigned reset=0;reset<2;reset++){
  bool v=ASUSRcsResetWa::isSignature801State(0,4,0,0,0,reset);
  printf("head=0 tail=4 ipehr=0 instdone=0 csflfsm=0 reset=%u -> heuristic=%d\n",reset,v);
 }
}
#include "ASUSAdlpRenderWaRestore.hpp"
struct MaskCase {
 MaskCase(){
  unsigned count=0;
  auto rd=[](uint32_t r)->uint32_t{
    if(r==0x9424u)return 0;
    if(r==0x5f10u)return 0x00400000u;
    if(r==0x9550u)return 0x200u;
    return 0xffffffffu;
  };
  auto wr=[&](uint32_t r,uint32_t){count++;printf("mock write (discarded) at %x\n",r);};
  auto mask=ASUSAdlpRenderWaRestore::applySharedGtWAs(rd,wr);
  printf("mask=0x%x, valid CG banks=1 of 3, write attempts=%u, simulated persistence=0\n",mask,count);
 }
} maskCase;
