// Offline only. Models the caller's deadline check at kern_gen11.cpp:3683.
#include "ASUSFwGracePolicy.hpp"
#include "ASUSRcsResetWa.hpp"
#include <cassert>
#include <cstdio>
using namespace ASUSFwGracePolicy;
constexpr uint64_t ms=1000000,grace=15*ms;
struct Sim {
 State s{};
 uint64_t next=0;unsigned drop=0;uint64_t mediaEnd=0;
 void tick(uint64_t now) {
  while(next && next<=now) {
   auto t=next;onTimerTick(s,t,&drop,&next);
   if(drop&2)mediaEnd=t;
  }
 }
 SubmitToken start(uint32_t dom,uint64_t now) {
  tick(now); SubmitToken token{};uint32_t extra;
  auto need=beginSubmit(s,dom,now,grace,nullptr,&token);
  if(need)finishWake(s,token,need,now,grace,&extra);
  return token;
 }
 uint64_t finish(SubmitToken token,uint64_t now) {
  uint64_t arm;endSubmit(s,token,now,grace,&drop,&arm);
  if(!drop && arm)next=(arm>now?arm:now+2*ms);
  return arm;
 }
};
int main(){
 Sim n;n.finish(n.start(7,0),0);
 for(uint64_t t=8333333;t<=1000*ms;t+=8333333)n.finish(n.start(1,t),t);
 printf("8.333ms stream: media released %.3fms, held at 1s=%u",n.mediaEnd/1e6,n.s.heldDom);
 n.tick(1050*ms);printf(", after stop=%u\n",n.s.heldDom);assert(n.mediaEnd==grace && n.s.heldDom==0);
 Sim x;SubmitToken old{};beginSubmit(x.s,1,0,grace,nullptr,&old);flushNow(x.s,ms);
 unsigned extra;finishWake(x.s,old,1,2*ms,grace,&extra);x.finish(old,2*ms);
 printf("late completion after flush held=%u extra=%u stale=%u\n",x.s.heldDom,extra,x.s.staleWakeDrops);
 for(int delay=14;delay<=20;delay++){
  Sim m;auto render=m.start(1,0);
  auto b=m.start(4,delay*ms);
  auto arm=m.finish(b,delay*ms);
  m.tick((delay+1)*ms);m.finish(render,(delay+1)*ms);
  m.tick(1000*ms);assert(m.s.heldDom==0);
  printf("other finishes at %dms, first arm=%.1fms, active=%u timerArmed=%d scheduled=%d held@1s=%u\n",delay,arm/1e6,m.s.activeSubmitters,m.s.timerArmed,m.next!=0,m.s.heldDom);
 }
 Sim t;t.start(7,0);printf("media: submitters=%u ",t.s.activeSubmitters);flushNow(t.s,ms);printf("inFlightBeforeFlush=%u\n",t.s.inFlightBeforeFlush);
 assert(t.s.inFlightBeforeFlush==1 && t.s.inFlightDomRefsBeforeFlush==3);
 ASUSRcsResetWa::Diag801Record rec{};
 ASUSRcsResetWa::recordResetOutcome(rec,false,true,true,false,true);
 assert(rec.genericResetSucceededCount==1 && rec.sig801ResetSucceededCount==0);
 ASUSRcsResetWa::recordResetOutcome(rec,true,true,true,false,true);
 assert(rec.genericResetSucceededCount==2 && rec.sig801ResetSucceededCount==1 && rec.sig801PostResetWorkResubmittedCount==1);
 printf("submitters and domRefs separated; generic=2 signature801=1 postResubmitted801=1\n");
}
