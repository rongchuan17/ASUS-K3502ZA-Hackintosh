#include <cassert>
#include <cstdio>
#include "ASUSRcsPriSched.hpp"
using namespace ASUSRcsPriSched;
int main(){
 alignas(64) static unsigned char data[0x4100]={};
 unsigned char *ch[64]={data};
 uint64_t masks[4]={1},*m[4];
 int32_t credits[4]={4},cur[4]={},*c[4],*pos[4],max0=16;
 for(int i=0;i<4;i++){m[i]=masks+i;c[i]=credits+i;pos[i]=cur+i;}
 auto &head=*reinterpret_cast<uint64_t*>(data+kChanHeadOff);
 auto &tail=*reinterpret_cast<uint64_t*>(data+kChanTailOff);
 for(int mode=0;mode<5;mode++){
  unsigned past=0,moved=0;
  for(unsigned h=0;h<512;h++){
   head=h;tail=(h+1)&511;auto old=tail;
   auto &flags=*reinterpret_cast<uint32_t*>(data+h*kChanItemStride+kChanItemFlagsOff);
   flags=mode==4?4:0;
   Service svc{};QueueSamples q{};void *el0=nullptr,*el1=nullptr;
   auto call=[&]()->uint64_t{
    assert(flags&4);
    if(mode==1||mode==4)tail=(h+2)&511;
    head=mode==3?((h+511)&511):(mode==0?old:((h+2)&511));
    el0=data;return 8;
   };
   evalRcsWorkQueuesSingleEl(&el0,&el1,m,pos,c,&max0,ch,0,0,nullptr,16,call,nullptr,nullptr,nullptr,&q,nullptr,nullptr,&svc);
   assert(el0&&!el1 && q.nonemptyCalls==1 && !q.noProgress);
   past+=q.advancedPastSnapshot;moved+=tail!=old;
  }
  assert(past==((mode>=1&&mode<=3)?512:0));
  printf("mode %d past=%u tail changed=%u\n",mode,past,moved);
 }
}
