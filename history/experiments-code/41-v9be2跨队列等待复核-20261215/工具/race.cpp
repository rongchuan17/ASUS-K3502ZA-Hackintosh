#include <atomic>
#include <thread>
#include <cstdio>
#include <cassert>
#include <cstring>
#include <ctime>
static std::atomic<unsigned> gate{0};
static void freezePoint() {
 if(gate.load()==1){gate.store(2);while(gate.load()!=3)std::this_thread::yield();}
}
#include "old.inc"
#include "new.inc"
template<class B>static void fill(B &b,unsigned stamp){
 assert(b.beginWrite());
 auto r=b.records[63];r.index=32;r.stamp=stamp;
 b.append(r);b.endWrite();
}
template<class B>static bool hit(const B &b,unsigned stamp) {
 for(const auto &r:b.records)if(r.begin && r.begin==r.end && r.index==32 && r.stamp==stamp)return true;
 return false;
}
template<class B>static void overlap(bool fixed,bool evict) {
 B b{};
 if(evict)for(int i=0;i<64;i++)fill(b,unsigned(1+i));
 gate.store(1);std::thread worker([&](){fill(b,65);});
 while(gate.load()!=2)std::this_thread::yield();
 const unsigned target=evict?1u:65u;
 b.freeze(32,target);unsigned mid=b.frozen;
 assert(mid==(fixed?2u:1u));assert(!b.beginWrite()); b.freeze(33,77);
 gate.store(3);worker.join();gate.store(0);
 assert(b.faultIndex==32 && b.faultStamp==target && b.frozen==1 && b.writer==0);
 assert((b.reserved==(hit(b,target)?1u:2u))==fixed);
 printf("%s %s mid=%u flagged=%u actual=%u\n",fixed?"candidate":"baseline",evict?"wrap":"insert",mid,b.reserved,hit(b,target)?1:2);
}
template<class B>static void liveRace(){
 for(int rep=0;rep<128;rep++) {
  B b{};std::atomic<bool> fired{false};std::atomic<int> ready{0};
  auto fn=[&](unsigned lane){
   ++ready;while(!fired.load())std::this_thread::yield();
   for(unsigned j=0;j<256;j++)if(b.beginWrite()){
    typename std::remove_reference<decltype(b.records[0])>::type r{};
    r.index=32;r.stamp=j+1+256*lane;b.append(r);b.endWrite();
   }
  };
  std::thread f(fn,0),g(fn,1);
  while(ready.load()<2)std::this_thread::yield();
  fired=true;
  for(int j=0;j<rep%8;j++)std::this_thread::yield();
  b.freeze(32,33);f.join();g.join();
  assert(b.frozen==1 && !b.writer && b.reserved==(hit(b,33)?1u:2u));
  assert(!b.beginWrite());
 }
}
int main(){
 static_assert(sizeof(Old::RecentBuffer)==sizeof(New::RecentBuffer));
 for(bool wrap:{false,true}){overlap<Old::RecentBuffer>(false,wrap);overlap<New::RecentBuffer>(true,wrap);}
 for(unsigned j=0;j<260;j++){
  Old::RecentBuffer o{};New::RecentBuffer n{};
  for(unsigned k=0;k<j;k++){fill(o,k+1);fill(n,k+1);}
  o.freeze(32,32);n.freeze(32,32);
  assert(memcmp(&o,&n,sizeof(n))==0);
 }
 New::RecentBuffer n{};assert(n.beginWrite());n.freeze(32,2);assert(n.frozen==2);n.endWrite();
 assert(n.frozen==1 && n.reserved==2 && n.writer==0);
 liveRace<New::RecentBuffer>();
 puts("serial=260 races=128 early_exit=1 PASS");
}
