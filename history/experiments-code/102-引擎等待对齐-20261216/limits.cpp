#include <cassert>
#include <cstdio>
#include "AsusSlot1.hpp"
using namespace AsusSlot1;
int main(){
 constexpr uint64_t page=0x12345001,src=0x11234003,base=0xffff800000000000ULL;
 unsigned tests=0;
 auto run=[&](uint64_t slot,uint64_t source,uint64_t prev,uint64_t b,uint64_t limit,int mode,Result expect){
  int reads=0,flushes=0;tests++;
  auto v=attempt(slot,source,prev,1,mode==1?2:1,b,limit,
    [&](uint32_t p,uint64_t va){assert(p==page>>12 && va==base+page-1);return mode!=2;},
    [&]{return ++reads!=mode-3;},[&]{return mode!=3;},
    [&](uint64_t pa){assert(pa==page-1);flushes++;});
  assert(v==expect && flushes==int(expect==Target||mode==6));
 };
 for(int mode=0;mode<7;mode++)run(page,src,page,base,base+page+4095,mode,mode==0?Target:mode==1?Cold:mode==2?NotRam:mode==3?Source:Changed);
 for(unsigned f=0;f<4096;f++)if(f!=1){
  uint64_t bad=(page-1)|f;run(bad,src,bad,base,~0ULL,0,Range);
 }
 for(int i=39;i<64;i++){
  uint64_t bad=page|(1ULL<<i);
  run(bad,src,bad,base,~0ULL,0,Range);
  run(page,bad,page,base,~0ULL,0,Range);
 }
 run(page,src,page,base,base+page+4094,0,Range);
 run(page,src,page,0,~0ULL,0,Range);
 run(page,src,page,base+1,~0ULL,0,Range);
 run(page,src,page,base,base,0,Range);
 run(page,page,page,base,~0ULL,0,Range);
 run(page,src,0,base,~0ULL,0,Cold);
 run(1,src,1,base,~0ULL,0,Range);
 printf("%u guard cases PASS\n",tests);
}
