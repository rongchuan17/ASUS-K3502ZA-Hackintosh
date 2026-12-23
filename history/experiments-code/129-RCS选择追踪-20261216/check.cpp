#include "original.hpp"
#include "ASUSRcsPriSched.hpp"
#include "AsusQ1.hpp"
#include <cassert>
#include <cstdio>
#include <cstring>
#include <random>
using namespace ASUSRcsPriSched;
struct State {
 alignas(64) uint8_t ch[8][0x4100];
 uint64_t mask[4], wait, res;
 int32_t cur[4],cred[4],max;
 uint32_t blocks,rcs,seen,calls;
 bool busy,placed,thr[4];
};
static State a,b;
template<bool isnew,class T>
void run(State& s,T& q,unsigned n) {
 uint8_t* ch[64]={};uint64_t* m[4];int32_t* cur[4],*cr[4];
 for(int i=0;i<4;i++){m[i]=s.mask+i;cur[i]=s.cur+i;cr[i]=s.cred+i;}
 for(int i=0;i<8;i++)ch[i]=s.ch[i];
 void* el=s.busy?&s:nullptr,*el1=nullptr;
 auto call=[&]()->uint64_t{
  s.calls++;
  if(s.calls==1 && (n&8))s.wait|=1ULL<<((n>>4)&7);
  if(s.calls>=(n%3)+1)el=&s;
  return 17+s.calls;
 };
#define ARGS &el,&el1,m,cur,cr,&s.max,ch,s.wait,0,s.thr,16,call,&s.blocks,&s.rcs,&s.seen,&q,&s.wait
 if constexpr(isnew) {
  AsusQ5::Choice choice{};
  s.res=ASUSRcsPriSched::evalRcsWorkQueuesSingleEl(ARGS,nullptr,&choice);
  assert(bool(choice.value)==bool(q.selected));
  if(q.selected){
   assert(((choice.value>>8)&15)>0);
   assert(bool(choice.value&(1<<19))==bool(q.peerVacant));
   assert((((choice.value>>12)&63)!=(choice.value&63))==bool(q.peerQueued));
  }
 }
 else s.res=Original::evalRcsWorkQueuesSingleEl(ARGS);
 s.placed=el!=nullptr;
}
int main(){
 AsusQ1::Probe p{};uint64_t now=100;
 auto clk=[&]{return now;};
 for(auto d:{1,1000000,1000001,3000000,3000001,5000000,5000001,50000000,50000001,60000000}){
  p.sample(false,clk);p.sample(true,clk);now+=d;p.sample(true,clk);p.sample(false,clk);
 }
 for(auto v:p.bins)assert(v==2);
 assert(!p.first&&!p.lost&&p.lastLong==now);
 p.sample(true,[&]{p.sample(true,clk);return now+1;});
 assert(p.lost==1&&p.first==now);
 std::mt19937 rng(17);unsigned found=0,empty=0,busy=0;
 for(unsigned n=0;n<32768;n++){
  memset(&a,0,sizeof(a));a.wait=rng()&255;a.busy=n%13==0;
  for(int j=0;j<4;j++){a.mask[j]=rng()&255;a.cur[j]=rng()%65;a.cred[j]=rng()%6;a.thr[j]=rng()%16==0;}
  for(auto& c:a.ch){
   unsigned h=rng()%512;
   *(uint64_t*)(c+kChanHeadOff)=h;
   *(uint64_t*)(c+kChanTailOff)=(h+rng()%4)&511;
   *(uint32_t*)(c+h*kChanItemStride+kChanItemFlagsOff)=rng()&12;
  }
  memcpy(&b,&a,sizeof(a));Original::QueueSamples old{};QueueSamples q{};
  run<false>(a,old,n);run<true>(b,q,n);
  assert(!memcmp(&a,&b,sizeof(a))&&!memcmp(&old,&q,sizeof(old)));
  assert(q.busyEntry==a.busy&&q.busyEntry+q.multiAfter==a.rcs);
  assert(q.peerScan==q.peerQueued+q.peerVacant&&q.peerScan<=q.multiAfter&&q.multiAfter<=q.selected);
  found+=q.peerQueued;empty+=q.peerVacant;busy+=q.busyEntry;
 }
 assert(found&&empty&&busy);printf("32768 matched queued=%u vacant=%u busy=%u timer bins PASS\n",found,empty,busy);
}
