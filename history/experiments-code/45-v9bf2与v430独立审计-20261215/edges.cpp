#include <cstdio>
#include <cassert>
#include "ASUSResetPendingReplay.hpp"
#include "ASUSGtFreqPolicy.hpp"
#include "ASUSFwGracePolicy.hpp"
#include "ASUSStrandedChannelDiag.hpp"
int main() {
  {
    using namespace ASUSResetPendingReplay;
    uint64_t empty[4]={}, pending[4]={0,0,11,0};
    State post{0,0,{0,0,12,0},12,13};
    bool a=shouldResubmitGuarded(capturePreReset(0,0,empty),post,post);
    bool b=shouldResubmitGuarded(capturePreReset(0,0,pending),post,post);
    bool c=shouldResubmitGuarded(capturePreReset(1,0,empty),post,post);
    printf("P0-1 allowed: pre-empty=%d item-changed=%d bank-changed=%d\n",a,b,c);
    assert(a&&b&&c);
  }
  {
    using namespace ASUSFwGracePolicy;
    State s{}; SubmitToken a,b; uint32_t wake,drop; uint64_t deadline;
    const uint64_t grace=5000000;
    beginSubmit(s,kDomRender,100,grace,&wake,&a);
    finishWake(s,a,wake,101,grace,&drop);
    assert(flushNow(s,102)==0);
    beginSubmit(s,kDomBlitter,103,grace,&wake,&b);
    finishWake(s,b,wake,104,grace,&drop);
    endSubmit(s,a,105,grace,&drop,&deadline);
    // kern_gen11.cpp 3894..3905: if (dropNow) {...} else if (armDeadlineNs...) {...}
    bool scheduled=(!drop && deadline);
    printf("K7 drop=%u deadline=%llu held=%u armed=%d scheduled_by_caller=%d\n",drop,deadline,s.heldDom,s.timerArmed,scheduled);
    assert(drop==kDomRender&&deadline&&s.timerArmed&&!scheduled);
    endSubmit(s,b,106,grace,&drop,&deadline);
    printf("K7 after both: active=%u held=%u armed=%d new_deadline=%llu\n",s.activeSubmitters,s.heldDom,s.timerArmed,deadline);
    assert(!s.activeSubmitters&&s.heldDom==kDomBlitter&&s.timerArmed&&!deadline);
  }
  {
    using namespace ASUSGtFreqPolicy;
    Config cfg{};State s{};
    selectAdaptiveFloorMhz(s,cfg,0,0);
    auto a=selectAdaptiveFloorMhz(s,cfg,6000000,1,0,6000000);
    auto b=selectAdaptiveFloorMhz(s,cfg,200000000,2,0,6000000);
    auto c=selectAdaptiveFloorMhz(s,cfg,400000000,3,0,6000000);
    printf("K2 live 6ms in each call: floor=%u,%u,%u busy=%u\n",a,b,c,s.lastBusyPct);
    assert(c<1500);
  }
  {
    using namespace ASUSStrandedChannelDiag;
    State s{};Observation o{};o.valid=15;o.slotsEmpty=1;o.flag1c3c=1;o.index=28;o.engine=1;o.submitted=24574;o.returned=24573;
    unsigned none=decideWakeKind(o,s);
    o.inWaitQueue=1;o.waitSatisfied=0;unsigned wait=decideWakeKind(o,s);
    o.inWorkQueue=1;o.chanTail=1;unsigned both=decideWakeKind(o,s);
    printf("P0-2 decision: no mask=%u unsatisfied=%u both masks and unconsumed work=%u\n",none,wait,both);
    assert(!none&&!wait&&both==2);
  }
}
