#include <initializer_list>
#include "ASUSBcsVisibility.hpp"
#include <cstdio>
#include <cassert>
using namespace ASUSBcsVisibility;
uint64_t pack(unsigned a,unsigned b){return a|(uint64_t(b)<<32);}
int main(){
 unsigned a,b,c,i,l,h,bank,id,pending,j,out[2],total=0,bad=0;
 while(scanf("%u%u%u%u%u%u%u%u%u%u%u%u",&a,&b,&c,&i,&l,&h,&bank,&id,&pending,&j,out,out+1)==12){
  ++total;
  assert(bank<2 && pending==~0u && j==i);
  auto run=[&](int at,unsigned pointer,int fault,unsigned finalLo=Complete,unsigned finalHi=0x60000){
   int delays=0,flush=0,reads=0;
   auto pair=[&](unsigned k){
    if(k==a)return (fault==1 && flush)?0ull:(unsigned long long)pack(b,c);
    assert(k==i);reads++;
    if(fault==2 && reads>1)return (unsigned long long)pack(l,h);
    return (unsigned long long)(delays>=at?pack(finalLo,finalHi):pack(l,h));
   };
   auto ptr=[&](){return fault==3 && flush?2u:pointer;};
   auto active=[&](){return (fault==4 || (fault==5 && flush))?0:id;};
   auto p=inspect(i,l,h,pair,ptr,active,[&](){++flush;},[&](){++delays;});
   assert(delays<=8 && delays==int(p.polls) && flush==int(p.refreshed) && flush<=1);
   if(p.reason<=Active)assert(!flush && !delays);
   return p;
  };
  Probe p=run(9,i,0);
  if(id==(h>>15)){assert(!p.reason);continue;}
  ++bad;
  assert(p.reason==Expired && p.polls==8 && id==12 && i==1 && l==Wait && h==0x30004);
  record(p,out);
  for(unsigned n=0;n<=8;n++){
   auto q=run(n,i,0);
   assert(q.reason==Stable && q.polls==n && q.lastLo==Complete);
   unsigned synthetic[]={24,12<<5};
   record(q,synthetic);record(q,out);
   assert(run(n,i,0,Wait,0x60004).reason==Stable);
  }
  for(unsigned k:{0u,2u,5u,6u,17u,~0u})assert(run(0,k,0).reason==Pointer);
  for(int f:{1,2,3,5})assert(run(0,i,f).reason==Moved);
  assert(run(0,i,4).reason==Active);
  assert(run(0,i,0,Complete,0x60004).reason==Expired);
  assert(run(0,i,0,Complete,0x48000).reason==Moved);
  assert(run(0,i,0,0,0).reason==Moved);
 }
 assert(total==208 && bad==2 && stats.first.nativeId==6 && stats.expired==2 && stats.confirmed==18 && stats.stable==36);
 puts("208 pairs, 206 bypass, 2 unresolved with unchanged HWS. Synthetic convergence 0..8, stale decode, pointer, active, split, movement passed.");
}
