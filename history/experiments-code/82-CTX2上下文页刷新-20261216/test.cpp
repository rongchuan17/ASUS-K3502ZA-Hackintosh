#include "page.hpp"
#include <cassert>
#include <cstdio>
#include <array>
#include <thread>
#include <atomic>
#include <chrono>
using namespace AsusCtx2;
static constexpr uint64_t start=0xffffff8000500000ULL;
static constexpr uint32_t ppn=0x123456;
static constexpr uint64_t pte=(uint64_t(ppn)<<12)|1;
static std::atomic<unsigned> count;
static Result test(uint64_t addr=start,uint32_t idx=0x41,uint32_t pn=ppn,uint64_t entry=pte,
                   uint32_t header=0x11081019,int failcpu=0,int failgpu=0){
 int c=0,g=0,r=0,f=0;
 auto result=attempt(addr,idx,[&](uint64_t va){assert(va==addr+4096);return ++c==failcpu?0u:pn;},
  [&](uint32_t i){assert(i==idx);return ++g==failgpu?entry^0x1000ULL:entry;},
  [&](uint64_t va){assert(va==addr+4096);r++;return header;},
  [&](uint64_t va){assert(va==addr+4096&&r==1&&f==0);f++;});
 assert(f<=1 && r<=1);
 if(result==Target)assert(c==4&&g==4&&f==1&&!failcpu&&!failgpu&&entry==pte&&pn==ppn);
 if(f && result!=Target)assert(result==Changed&&(failcpu==4||failgpu==4));
 ++count;return result;
}
int main(){
 assert(test()==Target);
 for(auto b:std::array<uint64_t,5>{0,start+1,0x800000000000ULL,0x7ffffffff000ULL,~4095ULL})assert(test(b)==Unmapped);
 for(auto p:{0,1,0x100000})assert(test(start,p)==Unmapped);
 for(int i=1;i<=4;i++){
  assert(test(start,65,ppn,pte,0x11081019,i)!=Target);
  assert(test(start,65,ppn,pte,0x11081019,0,i)!=Target);
 }
 for(uint32_t h:{0u,0xffffffu,0xbfbfbfu,~0u,0x11000005u})assert(test(start,65,ppn,pte,h)==Header);
 assert(test(start,65,0)==Unmapped);
 assert(test(start,65,ppn,pte-1)==Unmapped);
 assert(test(start,65,ppn,~0ULL)==Unmapped);
 std::thread threads[8];
 for(unsigned j=0;j<8;j++)threads[j]=std::thread([j]{
  for(unsigned i=1;i<=8192;i++){
   assert(test(start,65,ppn+(i<<j))==Different);
   uint32_t h=(i*0x9245f2u+j);
   assert(test(start,65,ppn,pte,h)==((h&0x1f801000)==0x11001000?Target:Header));
  }
 });
 for(auto &t:threads)t.join();
 printf("page checks %u PASS\n",count.load());
}
