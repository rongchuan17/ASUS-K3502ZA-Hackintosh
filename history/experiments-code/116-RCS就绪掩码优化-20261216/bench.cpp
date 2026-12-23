#define main test_main
#include "check.cpp"
#undef main
#include <time.h>
#include <algorithm>
template<bool alt> __attribute__((noinline)) double timeEval(unsigned count) {
 auto t=clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
 QueueSamples stats{};
 Original::QueueSamples base{};
 for(unsigned i=0;i<count;i++){
  __asm__ volatile("" ::: "memory");
  a.calls=0;
  if constexpr(alt)run<true>(a,stats,0);
  else run<false>(a,base,0);
 }
 auto dt=clock_gettime_nsec_np(CLOCK_UPTIME_RAW)-t;
 __asm__ volatile("" :: "r"(&stats),"r"(&base) : "memory");
 return double(dt)/count;
}
int main(){
 for(int mode=0;mode<5;mode++){
  memset(&a,0,sizeof(a));
  a.mask[0]=mode==0?0:mode==1?1:255;
  if(mode==4)a.mask[1]=a.mask[2]=a.mask[3]=255;
  if(mode==1||mode==3||mode==4)*(uint64_t*)(a.ch[0]+kChanTailOff)=1;
  timeEval<false>(1000);timeEval<true>(1000);
  for(int i=0;i<20;i++){
   double old,newer;
   if(i%4==0||i%4==3){old=timeEval<false>(100000);newer=timeEval<true>(100000);}
   else {newer=timeEval<true>(100000);old=timeEval<false>(100000);}
   printf("%d %d %.3f %.3f\n",mode,i,old,newer);
  }
 }
}
