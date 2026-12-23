#include "AsusQ5.hpp"
#include <thread>
#include <cstdio>
#include <cassert>
static AsusQ5::Trace r{};
static uint64_t out[2051];
int main(){
 std::thread jobs[4];
 for(auto &job:jobs)job=std::thread([]{
  for(unsigned i=0;i<50000;i++){
   AsusQ5::Choice c{};
   c.record(i%64,i%4,1+i%511,false,false);
   r.append(c,i*1000ULL);
  }
 });
 for(auto &job:jobs)job.join();
 r.snapshot(out);
 assert(out[0]==200000&&out[2049]==200000);
 for(unsigned i=1;i<=2048;i++)assert((out[i]>>8)&15);
 for(unsigned i=0;i<2048;i++){
  AsusQ5::Choice c{};
  c.record(63,3,511,!(i%2),true);
  c.peer(i%2?0:-1,63);
  r.append(c,((1ULL<<38)-1024+i)*1000ULL);
 }
 r.snapshot(out);
 out[2050]=((1ULL<<38)+1024)*1000ULL;
 assert(fwrite(out,sizeof out,1,stdout)==1);
}
