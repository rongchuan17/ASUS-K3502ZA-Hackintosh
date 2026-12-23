#include "ASUSCsbSemWaitFix.hpp"
#include "ASUSBcsCsbSettle.hpp"
#include <cassert>
#include <cstdio>
int main(){
 using namespace ASUSCsbSemWaitFix;
 State s{};
 for(unsigned e=0;e<6;e++){
  for(unsigned c=0;c<64;c++){
   auto &g=selectGuard(s,e,c,2047-c,c+1,c+2,c+3);
   g.lastCtxId=2047-c;g.sameCount=4;g.stagnantCount=12;
  }
 }
 resetEngine(s,1);
 for(unsigned e=0;e<6;e++)for(unsigned c=0;c<64;c++){
   auto &g=selectGuard(s,e,c,2047-c,c+1,c+2,c+3);
   assert(g.sameCount==(e==1?0:4));
   complete(s,e,2047-c,c+1000);
   assert(g.sameCount==(e==1?0:4));
   complete(s,e,2047-c,c+1);
   assert(!g.sameCount&&!g.stagnantCount);
 }
 for(unsigned i=0;i<4;i++){
   auto &g=selectGuard(s,2,33,12,5,6,7);
   g.lastCtxId=12;g.sameCount=4;
   assert(!selectGuard(s,2,33,12+(i==0),5+(i==1),6+(i==2),7+(i==3)).sameCount);
 }
 using namespace ASUSBcsCsbSettle;
 uint32_t w[]={0x888,0x60000180},c[]={0x18,0x60000180};
 noteReason(Wait,0x60004,w);noteReason(Complete,0x60000,c);
 noteReason(Wait,0x30004,c);noteReason(Complete,0x30000,w);
 assert(!sameIdToWait&&!sameIdToComplete);
 noteReason(Wait,0x60004,c);noteReason(Complete,0x60000,w);
 assert(sameIdToWait==1&&sameIdToComplete==1);
 printf("PASS 384 guard slots, reset isolation, identity replacement, same-ID counters; state bytes=%zu\n",sizeof(s));
}
