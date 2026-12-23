#include "AsusQ5.hpp"
#include <thread>
#include <cassert>
#include <cstdio>
static AsusQ5::Trace r{};
static uint64_t a[2051],b[2050];
int main(){
 std::thread jobs[4];
 for(unsigned k=0;k<4;k++)jobs[k]=std::thread([k]{
  for(unsigned i=0;i<50000;i++){
   AsusQ5::Choice c{};
   c.record(2+k,k,1,false,false);
   c.begin(2,0,false,k+1);
   c.startNs=1000000000ULL;
   r.append(c,c.startNs+(k+5)*1000);
  }
 });
 unsigned checked=0;
 for(unsigned i=0;i<513;i++){
  if(i==512)for(auto &job:jobs)job.join();
  r.snapshot(a);r.snapshotDetails(b);
  assert(a[0]<=a[2049]&&a[2049]<=b[0]&&b[0]<=b[2049]);
  for(uint64_t j=b[2049]>2048?b[2049]-2048:0;j<a[0];j++){
   uint64_t w=a[1+j%2048],d=b[1+j%2048];
   if(!(w&0xf00)||((w>>21)&31)!=(j>>11)%32||(d>>32)!=j+1)continue;
   unsigned k=(w>>6)&3;
   assert(((d>>12)&15)==k+1&&((d>>16)&65535)==k+5);checked++;
  }
 }
 assert(a[0]==200000&&checked>2000);
 printf("PASS 200000 records, 513 snapshots, %u checked pairs including repeated reads\n",checked);
}
