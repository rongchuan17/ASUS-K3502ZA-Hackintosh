#include <cassert>
#include <cstdio>
#include "ASUSRcsPriSched.hpp"
using namespace ASUSRcsPriSched;
static void simulate(int mode){
 alignas(64) static unsigned char mem[4][0x4100]={};
 unsigned char *channels[64]={}; uint64_t masks[4],*m[4];
 int32_t credits[4],cursor[4]={},*c[4],*pos[4],max0=16;
 bool throttle[4]={};unsigned n[4]={},last[4]={},gap[4]={};
 for(int i=0;i<4;i++){
  channels[i]=mem[i];masks[i]=1ULL<<i;m[i]=masks+i;
  credits[i]=4;c[i]=credits+i;pos[i]=cursor+i;
  *reinterpret_cast<uint64_t*>(mem[i]+kChanTailOff)=(mode==4 && i==1)?0:1;
 }
 if(mode==2)throttle[2]=true;
 if(mode==3)credits[3]=0;
 Service svc{};void *el0=nullptr,*el1=nullptr;
 for(unsigned t=1;t<=10000;t++){
  el0=nullptr;
  uint64_t wait=(mode==5?2:0);
  auto call=[&]()->uint64_t{
   for(int i=0;i<4;i++)if(masks[i]){
    assert(!el0 && !throttle[i] && credits[i]>0 && !(masks[i]&wait));
    assert(!(mode==4 && i==1));
    el0=mem[i];n[i]++;
    if(t-last[i]>gap[i])gap[i]=t-last[i];
    last[i]=t;
   }
   return 8;
  };
  evalRcsWorkQueuesSingleEl(&el0,&el1,m,pos,c,&max0,channels,wait,0,throttle,16,call,nullptr,nullptr,nullptr,nullptr,&wait,nullptr,mode?&svc:nullptr);
  assert(el0 && !el1);
  for(int i=0;i<4;i++)assert(masks[i]==(1ULL<<i));
 }
 printf("mode=%d counts %u %u %u %u max dispatch gaps %u %u %u %u attempts %u grants %u\n",mode,n[0],n[1],n[2],n[3],gap[0],gap[1],gap[2],gap[3],svc.attempts,svc.grants);
 if(!mode)assert(n[0]==10000);
 if(mode==1)for(int i=0;i<4;i++)assert(n[i] && gap[i]<=13);
 assert(n[0]>=6600 && gap[0]<=2);
}
int main(){for(int i=0;i<=5;i++)simulate(i);}
