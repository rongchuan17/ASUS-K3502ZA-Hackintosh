#include <cassert>
#include <cstdio>
#include <ctime>
#include <cstdint>
#define ASUSBcsBatchTrace Old
#include "ASUSBcsBatchTrace.hpp"
#undef ASUSBcsBatchTrace
#undef ASUS_BCS_BATCH_TRACE_HPP
#include "../候选/kernel-cross41/source/ASUSBcsBatchTrace.hpp"
using namespace ASUSBcsBatchTrace;
static uint64_t now(){
 timespec t{};assert(clock_gettime(CLOCK_THREAD_CPUTIME_ID,&t)==0);
 return uint64_t(t.tv_sec)*1000000000+t.tv_nsec;
}
template<class B,class R>__attribute__((noinline))double run(){
 B b{};R r{};r.index=32u;r.declaredWords=12;r.copiedBytes=48;r.metadataStable=1;
 const int n=150000;uint64_t s=now();
 for(unsigned i=1;i<=n;i++){
  r.stamp=i;assert(b.beginWrite());b.append(r);b.endWrite();
  asm volatile(""::"r"(&b):"memory");
 }
 uint64_t d=now()-s;
 b.freeze(32,n);assert(b.next==n&&b.reserved==1&&b.frozen==1);
 return double(d)/n;
}
int main(){
 puts("block,position,variant,ns");
 for(int b=-2;b<24;b++)for(int j=0;j<4;j++){
  bool test=((j==1||j==2)^(b&1));
  double ns=test?run<RecentBuffer,Record>():run<Old::RecentBuffer,Old::Record>();
  if(b>=0)printf("%d,%d,%s,%.6f\n",b,j,test?"Cross41":"v9be2",ns);
 }
}
