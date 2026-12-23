#include <cstdio>
#include <cassert>
#include <cstdint>
#include <cstring>
#include <atomic>
#include <vector>
#include <thread>
#include <time.h>
#include <mach/mach_time.h>
#define ASUSWakeSourceTrace Old
#include "ASUSWakeSourceTrace.hpp"
#undef ASUSWakeSourceTrace
#include "../候选/kernel-pair38/source/ASUSWakeSourceTrace.hpp"
namespace N = ASUSWakeSourceTrace;
static uint64_t clockCalls,logicalTime;
static inline uint64_t hostTicks(){
#ifdef BENCH
 return mach_absolute_time();
#else
 __atomic_fetch_add(&clockCalls,1ull,__ATOMIC_RELAXED);return logicalTime;
#endif
}
static inline void absolutetime_to_nanoseconds(uint64_t time,uint64_t *v){*v=time;}
#define mach_absolute_time hostTicks
#define ASUSWakeSourceTrace Old
#include "oldpair.inc"
#undef ASUSWakeSourceTrace
#include "newpair.inc"
#undef mach_absolute_time
static void enable(unsigned m,unsigned pos){
 Old::published=N::published=!!(m&1);Old::bcsRecentPublished=N::bcsRecentPublished=!!(m&2);
 Old::buffer.frozen=N::buffer.frozen=!!(m&4);
 Old::bcsRecent.frozen=N::bcsRecent.frozen=!!(m&8);
 Old::buffer.next=N::buffer.next=pos;Old::bcsRecent.next=N::bcsRecent.next=pos;
}
template<bool alt> static inline void feed(unsigned eng,uint32_t i){
 uint32_t idx=i%6u,lo=i,hi=~i,type=i^0x1234u,ctx=i+79u;
 if constexpr(alt)asusWakeCsbPair(eng,idx,lo,hi,type,ctx);
 else {asusWakeSourceEvent(5070,eng,idx,lo,hi);asusWakeSourceEvent(5071,eng,idx,type,ctx);}
}
#ifndef BENCH
static void same(){
 static_assert(sizeof(Old::buffer)==sizeof(N::buffer)&&sizeof(Old::bcsRecent)==sizeof(N::bcsRecent));
 assert(!memcmp(&Old::buffer,&N::buffer,sizeof(N::buffer)));
 assert(!memcmp(&Old::bcsRecent,&N::bcsRecent,sizeof(N::bcsRecent)));
}
template<unsigned Count> static void validate(const N::Buffer<Count>&b){
 assert(b.next<Count);unsigned markers=0;
 for(uint32_t i=0;i<b.next;){
  const auto &v=b.events[i++];
  assert(v.begin==i&&v.end==i);
  if(v.event==9000){markers++;continue;}
  const auto &w=b.events[i++];assert(w.begin==i&&w.end==i);
  assert(v.event==5070&&w.event==5071&&v.engine==w.engine&&v.uptimeNs==w.uptimeNs&&v.a==w.a);
  assert(v.c==~v.b&&w.b==(v.b^0x1234u)&&w.c==v.b+79u);
 }
 assert(markers==!!b.frozen);
}
int main(){
 uint32_t total=0;
 for(unsigned m=0;m<16;m++)for(unsigned pos:{0u,1023u,4095u,UINT32_MAX-2u,UINT32_MAX-1u,UINT32_MAX}){
  enable(m,pos);
  for(uint32_t i=0;i<5000;i++){
   logicalTime=++total;
   unsigned eng=i%6u;bool live=((m&1)&&!(m&4))||(eng==2&&(m&2)&&!(m&8));
   clockCalls=0;feed<false>(eng,i);assert(clockCalls==2u*live);
   clockCalls=0;feed<true>(eng,i);assert(clockCalls==1u*live);
   if(i<8||i%512==0)same();
  }
  same();
  Old::buffer.freeze(total,24,19,11);N::buffer.freeze(total,24,19,11);
  Old::bcsRecent.freeze(total,32,55,44);N::bcsRecent.freeze(total,32,55,44);
  feed<false>(2,71);feed<true>(2,71);same();
 }
 unsigned concurrent=0;
 for(unsigned r=0;r<48;r++){
  enable(3,0);std::atomic<bool>go{false};std::vector<std::thread> workers;
  for(unsigned w=0;w<8;w++)workers.emplace_back([&,w]{
   while(!go.load(std::memory_order_acquire))std::this_thread::yield();
   for(unsigned j=0;j<48;j++){
    if((r%2)&&!w&&j==17)N::buffer.freeze(311,24,19,11);
    feed<true>(2,w*48+j);
   }
  });
  go.store(true,std::memory_order_release);for(auto &w:workers)w.join();
  assert(N::bcsRecent.next==768);if(!(r%2))assert(N::buffer.next==768);
  validate(N::buffer);validate(N::bcsRecent);concurrent+=N::bcsRecent.next/2;
 }
 printf("matched=%u states=16 positions=6 ABI=%zu/%zu concurrent_pairs=%u rounds=48 freeze_races=24\n",total,sizeof(N::buffer),sizeof(N::bcsRecent),concurrent);
}
#else
template<bool alt> __attribute__((noinline)) uint64_t bench(unsigned engine,unsigned n){
 auto t=clock_gettime_nsec_np(CLOCK_THREAD_CPUTIME_ID);
 for(unsigned i=0;i<n;i++)feed<alt>(engine,i);
 return clock_gettime_nsec_np(CLOCK_THREAD_CPUTIME_ID)-t;
}
int main(){
 puts("pass,mode,order,version,n,cpu_ns");
 for(int round=-1;round<16;round++)for(int j=0;j<4;j++){
  unsigned m=(j+round+4)%4;unsigned eng=m==0?0:2;
  unsigned mode=m==2?7:m==3?15:3;
  const unsigned n=65536u;enable(mode,0);
  for(int k=0;k<4;k++){
   bool variant=(k==1||k==2)^(round&1);
   uint64_t v=variant?bench<true>(eng,n):bench<false>(eng,n);
   if(round>=0)printf("%d,%u,%d,%d,%u,%llu\n",round,m,k,variant,n,(unsigned long long)v);
  }
  unsigned g=m<2?4*n:0, b=m==1||m==2?4*n:0;
  assert(Old::buffer.next==g&&N::buffer.next==g&&Old::bcsRecent.next==b&&N::bcsRecent.next==b);
 }
}
#endif
