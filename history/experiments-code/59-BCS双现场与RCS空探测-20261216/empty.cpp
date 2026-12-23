#include <cassert>
#include <cstdio>
#include "ASUSRcsPriSched.hpp"
using namespace ASUSRcsPriSched;
void run(bool enabled,int tier){
 alignas(64) static unsigned char data[4][0x4100]={};
 unsigned char *ch[64]={}; uint64_t masks[4],*m[4];
 int32_t credits[4],cur[4]={},*c[4],*pos[4],max0=16;
 for(int i=0;i<4;i++){
  ch[i]=data[i];masks[i]=1ULL<<i;m[i]=masks+i;
  credits[i]=4;c[i]=credits+i;pos[i]=cur+i;
  *reinterpret_cast<uint64_t*>(data[i]+kChanTailOff)=i==tier;
 }
 Service svc{};QueueSamples q{};
 for(int t=0;t<10000;t++){
  void *el0=nullptr,*el1=nullptr;
  auto call=[&]()->uint64_t{assert(masks[tier]);el0=ch[tier];return 8;};
  evalRcsWorkQueuesSingleEl(&el0,&el1,m,pos,c,&max0,ch,0,0,nullptr,16,call,nullptr,nullptr,nullptr,&q,nullptr,nullptr,enabled?&svc:nullptr);
  assert(el0==ch[tier]&&!el1);
 }
 printf("active=%d service=%d attempts=%u grants=%u empty=%u calls=%u\n",tier,enabled,svc.attempts,svc.grants,q.emptyProbes,q.nonemptyCalls);
}
int main(){for(int t=0;t<4;t++){run(false,t);run(true,t);}}
