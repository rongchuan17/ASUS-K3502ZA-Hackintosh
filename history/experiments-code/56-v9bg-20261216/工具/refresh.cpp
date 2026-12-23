#include "ASUSCsbRefresh.hpp"
#include <cstdio>
#include <cassert>
using namespace ASUSCsbRefresh;
int main(){
 alignas(64) uint32_t m[64]={}; unsigned tested=0;
 for(unsigned i=0;i<6;i++)for(unsigned e=0;e<6;e++)for(unsigned eq=0;eq<2;eq++)
 for(unsigned move=0;move<4;move++){
  unsigned off=16+2*i,prev=16+2*((i+5)%6);
  m[prev]=(6<<15)|(e==1?0x29:0x19);m[prev+1]=idle;
  auto a=m[off]=idle|(e==1?0x28:0x1c);
  auto b=m[off+1]=((eq?6:12)<<15)|(e==1?0:4);
  m[47]=i;
  unsigned count=0;
  auto read=[&](unsigned o){
   if(move==1 && o==0xbc && count++)return 7u;
   if(move==2 && o==off*4)return 0u;
   if(move==3 && o==(prev+1)*4)return 0u;
   return m[o/4];
  };
  assert(suspect(e,i,a,b,read)==(!move && ((e==1&&!eq)||(e==2&&eq))));
  assert(!suspect(e,6,a,b,read));
  assert(!suspect(e,i,idle|0x18,b,read));
  refresh(reinterpret_cast<uint8_t*>(m));
  assert(m[off]==a && m[off+1]==b);tested++;
 }
 printf("PASS refresh %u, real aligned CPU buffer only\n",tested);
}
