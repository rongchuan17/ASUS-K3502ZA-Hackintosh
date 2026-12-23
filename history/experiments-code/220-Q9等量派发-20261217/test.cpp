#include "bands.hpp"
#include <cassert>
#include <cstdio>
#include <initializer_list>
int main(){
 unsigned cases=0;
 auto test=[&](uint32_t h,uint32_t g,uint32_t n){
  uint64_t reached=0;uint32_t count=0;
  auto valid=bands::encode(h,g,n,[&](bands::Slice s){
   assert(s.row==reached && s.count && s.row%g==0);
   reached+=s.count;assert(reached<=h);
   if(reached<h)assert(s.count%g==0);
   ++count;
  });
  assert(valid==bool(h && g && n && n<=16));
  if(valid){
   assert(reached==h && count==((1+(h-1)/g)<n?1+(h-1)/g:n));
  }else assert(!reached&&!count);
  ++cases;
 };
 for(unsigned h=0;h<=4097;h++)for(auto g:{0u,1u,3u,8u,16u,128u,UINT32_MAX})for(unsigned n=0;n<=17;n++)test(h,g,n);
 for(auto h:{UINT32_MAX,UINT32_MAX-1,0x80000000u})for(auto g:{1u,7u,8u,0x80000000u,UINT32_MAX})for(unsigned n=0;n<=17;n++)test(h,g,n);
 printf("verified %u geometries\n",cases);
}
