#include "GTLive.hpp"
#include <cassert>
#include <cstdio>
#include <cstring>
#include <random>
using namespace ASUSGtFreqPolicy;
int main(){
 Config cfg{};State a{},b{};
 uint32_t i=0;
 for(uint64_t live:{6000000ULL,0ULL,6000000ULL,0ULL,0ULL}){
  uint64_t t=1000000ULL+210000000ULL*i;
  auto x=selectAdaptiveFloorMhz(a,cfg,t,2*i,7000000ULL*i,live);
  auto y=requestedFloor(b,cfg,t,2*i,7000000ULL*i,live);
  printf("%u live=%llu old=%u new=%u\n",i,live,x,y);
  if(i==2)assert(x==600&&y==1500);
  else assert(x==y);
  i++;
 }
 std::mt19937 g(42);unsigned count=0;
 for(unsigned j=0;j<5000;j++){
  State x{},y{};
  uint64_t time=0,active=0;uint32_t subs=0xfffffff0;
  Config c{};c.minFloorMhz=(j&1)?600:1200;
  for(int k=0;k<200;k++){
   time+=g()%450000000;
   if(g()%41==0)time+=1200000000;
   if(g()%127==0)time=1;
   active+=g()%20000000;subs+=g()%45;
   uint64_t live[]={0,5999999,6000000,6000001,249999999};
   auto l=live[g()%5];auto prior=x.curFloorMhz;
   auto u=selectAdaptiveFloorMhz(x,c,time,subs,active,l);
   auto v=requestedFloor(y,c,time,subs,active,l);
   assert(v>=u&&v<=1500);
   if(v!=u){assert(prior==1500&&v==1500&&l>=6000000);count++;}
   if(l>=6000000)assert(v==1500);
   assert(x.initialized==y.initialized&&x.windowStartNs==y.windowStartNs&&x.windowStartSubmits==y.windowStartSubmits&&x.windowStartActiveNs==y.windowStartActiveNs&&x.curFloorMhz==y.curFloorMhz&&x.lastBusyPct==y.lastBusyPct&&x.calmStreak==y.calmStreak&&x.transitions==y.transitions);
  }
 }
 assert(count);printf("1M comparisons passed, synthetic differences %u\n",count);
}
