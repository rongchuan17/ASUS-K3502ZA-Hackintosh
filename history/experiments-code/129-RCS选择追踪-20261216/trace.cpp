#include <initializer_list>
#include "AsusQ1.hpp"
#include <cassert>
#include <thread>
#include <cstdio>
#include <cstring>
using namespace AsusQ1;
int main(){
 Trace t{}; Probe a{},b{};
 uint64_t n=1;
 auto now=[&]{return n;};
 for(uint64_t d:{1ULL,1000000ULL,3000000ULL,3000001ULL,5000000ULL,5000001ULL,50000000ULL,50000001ULL,1100000000ULL}){
  a.sample(true,now,&t,2); b.sample(true,now);n+=d;
  a.sample(false,now,&t,2);b.sample(false,now);
  assert(!memcmp(&a,&b,sizeof(a)));
  if(d>3000000){
   auto w=t.words[t.count-1]; assert((w>>22)==n/1000 && (w&3)==2 && ((w>>2)&1048575)==(d/1000>1048575?1048575:d/1000));
  }else assert(t.count==0);
 }
 Trace r{};
 auto worker=[&](unsigned i){for(unsigned j=0;j<200000;j++)r.push((uint64_t(j)*3+i)*1000,4000000+i*1000,i);};
 std::thread x(worker,0),y(worker,1),z(worker,2);x.join();y.join();z.join();
 assert(r.count==600000);
 for(auto w:r.words)assert((w>>22)%3==(w&3)&&((w>>2)&1048575)==4000+(w&3));
 puts("Q2 boundary, saturation and 600000 writes PASS");
}
