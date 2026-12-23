#include "base.hpp"
#include "AsusQ3.hpp"
#include <thread>
#include <cassert>
#include <cstdio>
#include <cstring>
#include <atomic>
int main(){
 Original::Trace base{}; AsusQ3::Trace cand{};
 uint64_t expected=0;
 for(unsigned i=0;i<262144;i++){
  unsigned eng=i%4;
  uint64_t t=100000000ULL+i*1000000ULL,age=(i/4)%4096;
  bool complete=i%7!=0;
  base.submit(eng,t-1000*age);cand.submit(eng,t-1000*age);
  auto a=base.begin(eng,t,complete);auto b=cand.begin(eng,t,complete);
  if(i%3==0){base.submit(eng,t+1);cand.submit(eng,t+1);}
  auto end=t+(i%512)*1000;
  base.finish(a,end);cand.finish(b,end);
  if(!eng&&complete&&age){
    auto w=cand.rcs.words[expected%4096];
    assert((w>>54)==expected/4096 && ((w>>18)&0xfffffffffULL)==(t/1000));
    assert(((w>>17)&1)==(i%3==0) && (w&2047)==(age>=2047?2047:age));
    assert(((w>>11)&63)==(i%512>=63?63:i%512));expected++;
  }
  assert(cand.rcs.count==expected);
 }
 assert(base.count==cand.count && !memcmp(base.words,cand.words,sizeof(base.words)));
 assert(!memcmp(base.calls,cand.calls,sizeof(base.calls))&&!memcmp(base.changed,cand.changed,sizeof(base.changed)));
 AsusQ8::Trace q{};uint64_t raw[4099]={};std::atomic<int> done{0};
 std::thread th[4];
 for(auto &worker:th)worker=std::thread([&]{
  for(int i=0;i<100000;i++)q.record(2000000000ULL+i*1000,1010,4,false);
  done++;
 });
 while(done<4){q.snapshot(raw);assert(raw[0]<=raw[4097]);}
 for(auto &worker:th)worker.join();
 q.snapshot(raw);assert(raw[0]==400000 && raw[4097]==400000);
 for(unsigned i=0;i<4096;i++)q.record(((1ULL<<36)-2048+i)*1000ULL,i,i%64,i%2);
 q.snapshot(raw);raw[4098]=((1ULL<<36)+2048)*1000;
 FILE *f=fopen("fixture.bin","wb");assert(f&&fwrite(raw,1,sizeof(raw),f)==sizeof(raw));fclose(f);
 printf("262144 parity cases, %llu RCS, 400000 concurrent records PASS\n",expected);
}
