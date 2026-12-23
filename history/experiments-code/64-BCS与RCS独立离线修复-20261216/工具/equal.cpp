#include <cassert>
#include <cstdio>
#define ASUSRcsPriSched Ref
#include "../../56-v9bg-20261216/候选/rcs/source/ASUSRcsPriSched.hpp"
#undef ASUSRcsPriSched
#include "ASUSRcsPriSched.hpp"
using namespace ASUSRcsPriSched;
unsigned seed=8701;
unsigned rnd(){seed=seed*1664525u+1013904223u;return seed>>8;}
int main(){
 Ref::Service old{};
 Service now{};
 now.placed=~0u-320u;for(auto &x:now.last)x=now.placed;
 alignas(64) unsigned char data[4][0x4100]={};
 unsigned char *ch[64]={}; uint64_t masks[4],*m[4];
 int32_t credits[4],cur[4]={},*c[4],*pos[4],max0=16;
 bool blocked[4]={};
 for(int i=0;i<4;i++){ch[i]=data[i];m[i]=masks+i;c[i]=credits+i;pos[i]=cur+i;}
 for(unsigned t=0;t<500000;t++){
  uint64_t wait=0;
  for(int i=0;i<4;i++){
   masks[i]=(rnd()%32)?1ULL<<i:0;
   credits[i]=rnd()%21?4:0;
   blocked[i]=rnd()%27==0;
   if(rnd()%17==0)wait|=1ULL<<i;
   *reinterpret_cast<uint64_t*>(data[i]+kChanTailOff)=rnd()%3!=0;
  }
  unsigned fail=rnd()%6;
  auto run=[&](bool ref){
   void *el0=nullptr,*el1=nullptr;
   unsigned trace=0;
   auto call=[&]()->uint64_t{
    for(int i=0;i<4;i++)if(masks[i]&&!blocked[i]&&!(masks[i]&wait)){
     trace=trace*8+i+1;
     if(fail!=unsigned(i))el0=ch[i];
    }
    return 8;
   };
#define ARGS &el0,&el1,m,pos,c,&max0,ch,wait,0,blocked,16,call,nullptr,nullptr,nullptr,nullptr,&wait,nullptr
   if(ref)Ref::evalRcsWorkQueuesSingleEl(ARGS,&old);
   else evalRcsWorkQueuesSingleEl(ARGS,&now);
   assert(!el1);
   return trace;
  };
  auto r=run(true);assert(run(false)==r);
  assert(old.attempts==now.attempts && old.grants==now.grants && old.cursor==now.cursor && old.normalNext==now.normalNext);
  for(int q=1;q<4;q++){
   auto age=now.placed-now.last[q];assert(old.skipped[q]==(age>8?8:age));
  }
 }
 assert(now.placed<500000);
 printf("500000 serial decisions incl wrap passed attempts=%u grants=%u\n",now.attempts,now.grants);
}
