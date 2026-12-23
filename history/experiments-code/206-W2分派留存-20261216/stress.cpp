#include <cstdint>
#include <cstring>
#include <cstdio>
#include <cassert>
#include <thread>
#include <atomic>
#include "mock.hpp"
using namespace AsusB6;
struct Probe {uint32_t slot=3,incoming=6,reason=5,hi=393216,lastHi=196608;} probe;
alignas(64) uint8_t cs[256],acc[512],task[1024],buf[128],el[32],ctx[256],ch[128],base[8192];
uint32_t e[2]={24,0x600000c0};
auto now=[](){return uint64_t(77);};
template<class T> void put(uint8_t *p,T v){memcpy(p,&v,sizeof v);}
void reset(){
 buffer={0x36435342,1,88,0,{}};
 memset(keys,0,sizeof keys);pending=0;enabled=1;
 ASUSUiTimeoutDiag::reads=ASUSUiTimeoutDiag::fail=0;
}
int main(){
 put(cs+0x10,acc);put(cs+0x30,el);put(el,ctx);put(ctx+0x7c,6u);put(ctx+0xb8,ch);put(ch+0x20,33u);
 put(acc+0x150,task);put(task+0x288,buf);put(buf+0x38,base);put(base+33*64,19u);
 auto record=[](){arm(cs,e,probe,1,Reader{},now);};
 unsigned maxRead=0;
 for(unsigned f=0;f==0||f<=maxRead;f++){
  reset();ASUSUiTimeoutDiag::fail=f;record();
  assert(!claim(acc,e,now));auto *r=claim(cs,e,now);assert(r);
  finish(r,NativeReturned,Reader{},now);
  if(!f){maxRead=ASUSUiTimeoutDiag::reads;assert(r->valid==3&&r->before==19&&r->after==19);}
  else assert(r->valid!=3);
  assert(!claim(cs,e,now)&&r->seal==1);
 }
 reset();enabled=0;record();assert(!pending&&!buffer.used);
 reset();record();expire(acc);assert(pending);expire(cs);assert(!pending&&buffer.rows[0].outcome==Superseded);
 reset();record();assert(!claim(cs,e,[](){return 1000078ull;}));assert(buffer.rows[0].outcome==Unmatched);
 reset();record();uint32_t bad[2]={24,0x60000180};assert(!claim(cs,bad,now));
 reset();record();put(buf+0x38,base+64);finish(claim(cs,e,now),NativeReturned,Reader{},now);assert(buffer.rows[0].valid==1);put(buf+0x38,base);
 for(unsigned index=0;index<128;++index){
  reset();put(ch+0x20,index);record();assert(bool(buffer.rows[0].valid)==(32<=index&&index<36));
 }
 for(unsigned n=0;n<64;++n){
  reset();std::atomic<unsigned> won{0};
  auto skip=[](uint64_t,uint64_t,auto&){return false;};
  std::thread threads[8];
  for(auto &t:threads)t=std::thread([&](){
   for(int i=0;i<128;++i){
    arm(cs,e,probe,i+1,skip,now);
    if(auto *r=claim(cs,e,now)){++won;finish(r,NativeReturned,skip,now);}
   }
  });
  for(auto &t:threads)t.join();
  assert(!pending&&buffer.used==8);
  unsigned observed=0;
  for(unsigned i=0;i<8;++i){
   auto &r=buffer.rows[i];assert(r.seal==i+1);
   if(r.outcome==NativeReturned)observed++;else assert(r.outcome==Superseded);
  }
  assert(won==observed);
 }
 printf("PASS failed reads=%u, channels=128, 64 x 8 threads x 128 attempts\n",maxRead);
}
