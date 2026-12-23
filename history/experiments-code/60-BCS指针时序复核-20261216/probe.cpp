#include <initializer_list>
#include "ASUSBcsCsbSettle.hpp"
#include <cstdio>
#include <cassert>
using namespace ASUSBcsCsbSettle;
int main(){
 unsigned lo,hi,x,y;
 while(scanf("%x%x%x%x",&lo,&hi,&x,&y)==4){
  for(unsigned initial:{0u,1u})for(unsigned arrival:{0u,1u,8u,9u}){
   unsigned us=0;
   auto rd=[&](unsigned off)->unsigned{
    switch(off){
    case 0xbc:return initial||us>=1?1u:0u;
    case 0x40:return 0x60019;
    case 0x44:return 0x3ff8000;
    case 0x48:return us>=arrival?x:lo;
    case 0x4c:return us>=arrival?y:hi;
    default:assert(false);return 0;}
   };
   auto p=inspect(2,true,1,lo,hi,rd,[&](unsigned n){us+=n;});
   printf("initial=%u arrival=%u requested=%u result=%u\n",initial,arrival,us,p.result);
   assert(p.result==(!initial?0u:arrival<=8?1u:2u));
  }
 }
}
