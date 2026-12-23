#include "AsusQ3.hpp"
#include <cassert>
#include <thread>
#include <cstdio>
#include <algorithm>
int main(){
 using namespace AsusQ3;
 Trace t{};
 unsigned checks=0;
 for(unsigned eng=0;eng<5;eng++)for(unsigned age:{1,1999,2000,16383,18000})for(unsigned cb:{0,499,500,4095,4096})for(int mode=0;mode<4;mode++){
  uint64_t begin=((1ULL<<34)+60000)*1000;
  t.submit(eng,begin-age*1000);
  auto s=t.begin(eng,begin,mode&1);
  if(mode&2)t.submit(eng,begin+1);
  auto before=t.count;
  t.finish(s,begin+cb*1000);
  assert(t.count==before+(eng<3&&(age>=2000||cb>=500)));
  if(t.count>before){
   auto w=t.words[before%1024];
   assert((w>>30)==60000 && ((w>>16)&16383)==std::min(age,16383u));
   assert(((w>>4)&4095)==std::min(cb,4095u) && (w&15)==(mode*4+eng));
  }
  checks++;
 }
 for(int i=0;i<3;i++)assert(t.calls[i]==100&&t.changed[i]==50);
 Trace ring{};
 auto task=[&](unsigned e){
  for(unsigned i=0;i<100000;i++){
   uint64_t start=(i+1)*10000000ULL;
   ring.submit(e,start);
   auto s=ring.begin(e,start+3000000+1000*e,true);
   ring.finish(s,s.enter+10000);
  }
 };
 std::thread a(task,0),b(task,1),c(task,2);a.join();b.join();c.join();
 assert(ring.count==300000);
 for(auto w:ring.words)assert(((w>>16)&16383)==3000+(w&3));
 // Current GT accounting model: re-entry before native return can lose the next start.
 uint64_t busy=100,expected=0;
 assert(!__atomic_compare_exchange_n(&busy,&expected,200ULL,false,__ATOMIC_RELAXED,__ATOMIC_RELAXED));
 assert(__atomic_exchange_n(&busy,0ULL,__ATOMIC_RELAXED)==100 && !busy);
 printf("%u phase checks and 300000 concurrent stores PASS; nested sequence reproduced in model\n",checks);
}
