
#include <stdio.h>
#include <stdint.h>
#include <assert.h>
#include <array>
#include <random>
#include <vector>
#define ASUSRcsPriSched BC
#include "/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/kernel-v9bc/source/ASUSRcsPriSched.hpp"
#undef ASUSRcsPriSched
#include "ASUSRcsPriSched.hpp"
#include "ASUSBcsImageTrace.hpp"
#include "ASUSBcsTrace.hpp"
#include "ASUSFwGracePolicy.hpp"
using namespace ASUSFwGracePolicy;
static State gFwGraceState{};
static uint32_t gXeFwActiveSubmitters,gXeFwExpiredArmClamps,gXeFwGraceFlushes,gXeFwGraceHeldDom,gXeFwGraceHits,gXeFwGraceMisses,gXeFwGraceReleases,gXeFwInFlightBeforeFlush,gXeFwInFlightDomRefsBeforeFlush,gXeFwStaleWakeDrops,gXeFwTimerArmed;
static uint64_t gXeFwHoldNs[3];
static inline void xeFwGracePublishBegin(bool miss) {
    if (miss) __atomic_store_n(&gXeFwGraceMisses, gFwGraceState.misses, __ATOMIC_RELAXED);
    else __atomic_store_n(&gXeFwGraceHits, gFwGraceState.hits, __ATOMIC_RELAXED);
    __atomic_store_n(&gXeFwActiveSubmitters, gFwGraceState.activeSubmitters, __ATOMIC_RELAXED);
}
static void xeFwGraceSyncAtomicStats() {
	__atomic_store_n(&gXeFwGraceHits, gFwGraceState.hits, __ATOMIC_RELAXED);
	__atomic_store_n(&gXeFwGraceMisses, gFwGraceState.misses, __ATOMIC_RELAXED);
	__atomic_store_n(&gXeFwGraceReleases, gFwGraceState.releases, __ATOMIC_RELAXED);
	__atomic_store_n(&gXeFwGraceFlushes, gFwGraceState.flushes, __ATOMIC_RELAXED);
	__atomic_store_n(&gXeFwGraceHeldDom, gFwGraceState.heldDom, __ATOMIC_RELAXED);
	__atomic_store_n(&gXeFwStaleWakeDrops, gFwGraceState.staleWakeDrops, __ATOMIC_RELAXED);
	__atomic_store_n(&gXeFwInFlightBeforeFlush, gFwGraceState.inFlightBeforeFlush, __ATOMIC_RELAXED);
	__atomic_store_n(&gXeFwInFlightDomRefsBeforeFlush, gFwGraceState.inFlightDomRefsBeforeFlush, __ATOMIC_RELAXED);
	__atomic_store_n(&gXeFwExpiredArmClamps, gFwGraceState.expiredArmClamps, __ATOMIC_RELAXED);
	__atomic_store_n(&gXeFwTimerArmed, gFwGraceState.timerArmed ? 1u : 0u, __ATOMIC_RELAXED);
	__atomic_store_n(&gXeFwActiveSubmitters, gFwGraceState.activeSubmitters, __ATOMIC_RELAXED);
	for (int d = 0; d < 3; ++d) {
		__atomic_store_n(&gXeFwHoldNs[d], gFwGraceState.domHoldTotalNs[d], __ATOMIC_RELAXED);
	}
}


std::array<uint64_t,14> snap(){return {gXeFwActiveSubmitters,gXeFwExpiredArmClamps,gXeFwGraceFlushes,gXeFwGraceHeldDom,gXeFwGraceHits,gXeFwGraceMisses,gXeFwGraceReleases,gXeFwInFlightBeforeFlush,gXeFwInFlightDomRefsBeforeFlush,gXeFwStaleWakeDrops,gXeFwTimerArmed,gXeFwHoldNs[0],gXeFwHoldNs[1],gXeFwHoldNs[2]};}
int checks=0;
void check(){auto got=snap(); xeFwGraceSyncAtomicStats(); assert(got==snap());++checks;}
int main() {
 std::mt19937_64 r(91863);
 long oldReads=0,newReads=0;
 int cases=0;
 for(int i=-67*8;i<200000;++i){
  uint8_t pr[64];bool seen[64]={};
  for(auto &p:pr)p=i<0?((i+536)/67%2?255:1):(r()%5==4?255:r()%4);
  uint64_t masks[]={0,1,0x8000000000000000ULL,~0ULL,3,0x8000000000000001ULL,0xf0000,0xAAAA};
  uint64_t m=i<0?masks[(i+536)/67]:r();
  int cursor=i<0?(i+536)%67-1:int(r()%69)-2;
  bool a=true,b=true;
  auto u=BC::pickNextPriorityBit(m,cursor,[&](int j){++oldReads;return pr[j];},&a);
  auto v=ASUSRcsPriSched::pickNextPriorityBit(m,cursor,[&](int j){assert(!seen[j]);seen[j]=true;++newReads;return pr[j];},&b);
  assert(u==v && a==b); ++cases;
 }
 printf("scheduling cases=%d oldReads=%ld newReads=%ld\n",cases,oldReads,newReads);
 ASUSBcsImageTrace::Buffer im{}; ASUSBcsTrace::Buffer<512> tr{};
 for(unsigned i=0;i<=514;i++){im.next=i;tr.next=i;assert(im.full()==(i>=16));assert(tr.full()==(i>=512));}
 std::vector<SubmitToken> ts;
 uint64_t nowNs=1;
 for(int i=0;i<200000;i++){
  nowNs+=r()%5000000;
  uint64_t graceNs=r()%7?15000000:0;
  uint32_t fwDom=1+r()%7,needWake=0,dropNow=0;uint64_t armDeadlineNs=0;
  if(r()%30==0){flushNow(gFwGraceState,nowNs);xeFwGraceSyncAtomicStats();}
  else if(r()%6==0){onTimerTick(gFwGraceState,nowNs,&dropNow,&armDeadlineNs);xeFwGraceSyncAtomicStats();}
  else if(ts.empty()||(ts.size()<16 && r()%2)){
   SubmitToken fwTok{};
   ASUSFwGracePolicy::beginSubmit(gFwGraceState, fwDom, nowNs, graceNs, &needWake, &fwTok);
			xeFwGracePublishBegin(needWake != 0u);
			
   check();ts.push_back(fwTok);
   if(needWake){
    if(r()%50==0){flushNow(gFwGraceState,nowNs);xeFwGraceSyncAtomicStats();}
    finishWake(gFwGraceState,fwTok,needWake,nowNs,graceNs,&dropNow);xeFwGraceSyncAtomicStats();
   }
  } else {
   int j=r()%ts.size();auto fwTok=ts[j];ts.erase(ts.begin()+j);uint64_t endGraceNs=graceNs;
   ASUSFwGracePolicy::endSubmit(gFwGraceState, fwTok, nowNs, endGraceNs, &dropNow, &armDeadlineNs);
		if (endGraceNs != 0 && !dropNow && !armDeadlineNs)
			__atomic_store_n(&gXeFwActiveSubmitters, gFwGraceState.activeSubmitters, __ATOMIC_RELAXED);
		else
			xeFwGraceSyncAtomicStats();
		
  }
  check();
 }
 printf("ForceWake checks=%d fields=14 stale=%u flushes=%u buffer boundaries=PASS\n",checks,gFwGraceState.staleWakeDrops,gFwGraceState.flushes);
}
