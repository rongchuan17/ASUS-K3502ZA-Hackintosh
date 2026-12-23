#include <cassert>
#include <cstdio>
#include "ASUSRcsPriSched.hpp"
using namespace ASUSRcsPriSched;
int main(){
 for(int target=1;target<4;target++){
  unsigned maximum=0,sum=0;
  for(int phase=0;phase<256;phase++){
   alignas(64) unsigned char data[4][0x4100]={};
   unsigned char *ch[64]={}; uint64_t masks[4],*m[4];
   int32_t credits[4],cur[4]={},*c[4],*pos[4],max0=16;
   for(int i=0;i<4;i++){
    ch[i]=data[i];masks[i]=1ULL<<i;m[i]=masks+i;
    credits[i]=4;c[i]=credits+i;pos[i]=cur+i;
   }
   auto tail=[&](int t)->uint64_t&{return *reinterpret_cast<uint64_t*>(data[t]+kChanTailOff);};
   tail(0)=1;
   Service svc{};
   for(int t=-128-phase;t<24;t++){
    if(t==0)tail(target)=1;
    void *el0=nullptr,*el1=nullptr;
    auto call=[&]()->uint64_t{
     int q=masks[0]?0:target;
     assert(masks[q] && tail(q));el0=ch[q];return 8;
    };
    evalRcsWorkQueuesSingleEl(&el0,&el1,m,pos,c,&max0,ch,0,0,nullptr,16,call,nullptr,nullptr,nullptr,nullptr,nullptr,nullptr,&svc);
    assert(el0&&!el1);
    if(el0==ch[target]){
     assert(t>=0 && t<18);
     sum+=t;if(unsigned(t)>maximum)maximum=t;break;
    }
    assert(t<23);
   }
  }
  printf("burst tier %d skipped mean %.3f max %u\n",target,sum/256.,maximum);
 }
}
