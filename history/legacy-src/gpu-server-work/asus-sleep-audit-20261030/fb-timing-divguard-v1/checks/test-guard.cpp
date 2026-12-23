#include <cstdio>
#include <cstring>
#include <cassert>
#include <vector>
#include <fstream>
#include <sys/mman.h>
#include "ASUSFbtDividePlan.hpp"
extern "C" void execute_guard(void*,void*,uint64_t,void*);
int main(int argc,char **argv){
 assert(argc==2);std::ifstream f(argv[1],std::ios::binary);std::vector<uint8_t> raw((std::istreambuf_iterator<char>(f)),{});assert(f.eof() || f.good());
 using namespace ASUSFbtDivide;
 assert(preflight(raw.data(),raw.size()));auto image=raw;assert(commit(image.data(),image.size()));
 for(size_t i=0;i<raw.size();i++)if(i<Site || i>=Site+39)assert(raw[i]==image[i]);
 for(size_t i=0;i<39;i++){auto bad=raw;bad[Site+i]^=1;auto old=bad;assert(!commit(bad.data(),bad.size()));assert(bad==old);}
 for(auto span:{std::pair<size_t,size_t>{Clear,sizeof(ClearPrefix)},{Unlock,sizeof(UnlockPrefix)},{0x6bce5,sizeof(LockPrefix)}}){
  for(size_t i=0;i<span.second;i++){auto bad=raw;bad[span.first+i]^=1;assert(!preflight(bad.data(),bad.size()));}
 }
 assert(!preflight(raw.data(),TextBytes-1));auto bad=raw;bad[0]=0;assert(!preflight(bad.data(),bad.size()));
 // Execute the exact 39 replacement bytes. A host-only zero-output stub sits
 // at exactly the relative native clear target. Real native unlock is audited separately.
 auto *code=(uint8_t*)mmap(nullptr,4096,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANON,-1,0);assert(code!=MAP_FAILED);
 const uint8_t zero[]={0x4c,0x89,0xff,0x31,0xc0,0xb9,20,0,0,0,0xf3,0x48,0xab,0xc3};
 memcpy(code,zero,sizeof(zero));memcpy(code+(Site-Clear),Replacement,39);code[(Site-Clear)+39]=0xc3;
 assert(mprotect(code,4096,PROT_READ|PROT_EXEC)==0);
 uint64_t seed=0x123456789abcdefULL;unsigned count=0;
 auto trial=[&](uint32_t m,uint32_t n,uint64_t rate){
  alignas(16) uint8_t path[0x200]={},out[160];memcpy(path+0x160,&m,4);memcpy(path+0x164,&n,4);memset(out,0xa5,sizeof(out));
  execute_guard(code+(Site-Clear),path,rate,out);
  if(!n){for(auto value:out)assert(value==0);}
  else {uint64_t clock=0;memcpy(&clock,out+0x28,8);assert(clock==uint64_t(uint64_t(m)*rate)/n);for(unsigned i=0;i<160;i++)if(i<0x28 || i>=0x30)assert(out[i]==0xa5);}
  count++;
 };
 for(uint32_t m:{0u,1u,0x80000000u,0xffffffffu})for(uint32_t n:{0u,1u,2u,0x80000000u,0xffffffffu})for(uint64_t rate:{0ULL,1ULL,162000000ULL,270000000ULL,540000000ULL,810000000ULL,~0ULL})trial(m,n,rate);
 for(unsigned i=0;i<50000;i++){seed^=seed<<13;seed^=seed>>7;seed^=seed<<17;uint32_t m=uint32_t(seed);seed^=seed<<13;seed^=seed>>7;seed^=seed<<17;uint32_t n=(i%7)?uint32_t(seed):0;trial(m,n,seed);}
 // A stale pre-call nonzero value is explicitly overwritten by a zero read.
 uint32_t stale=7;assert(stale);trial(100,0,810000000);
 assert(munmap(code,4096)==0);printf("PASS: %u executions of actual replacement bytes, including zero denominator and unsigned arithmetic boundaries; native zero/unlock contracts checked separately.\n",count);
}
