#include "source/src/NootedGreen/ASUSBcsImageTrace.hpp"
#include <cassert>
#include <cstdio>
#include <thread>
#include <vector>
struct Guarded { uint64_t left=0x123456789abcdef0; ASUSBcsImageTrace::Buffer data; uint64_t right=0xfedcba9876543210; };
int main(int argc,char **argv) {
 Guarded guarded;
 std::vector<std::thread> threads;
 for (unsigned t=0;t<16;t++) threads.emplace_back([&]{
  for(unsigned j=0;j<64;j++) if(auto *r=guarded.data.reserve()) {
   r->contextId=6; r->phase=0; r->startNs=100; r->endNs=200;
   r->descLo=0x402e7319; r->descHi=0x600000c0;
   r->bufferBytes=8192; r->context[1]=0x11001015;
   r->context[2]=0x22244; r->pphwsp[4]=0x30;
   ASUSBcsImageTrace::Buffer::commit(*r);
  }
 });
 for(auto &t:threads)t.join();
 assert(guarded.left==0x123456789abcdef0 && guarded.right==0xfedcba9876543210);
 for(unsigned i=0;i<16;i++)assert(guarded.data.records[i].begin==i+1 && guarded.data.records[i].end==i+1);
 auto *f=fopen(argv[1],"wb"); assert(f); assert(fwrite(&guarded.data,1,sizeof(guarded.data),f)==sizeof(guarded.data));fclose(f);
 puts("ABI size, concurrent capacity, guards, commit sequence: PASS");
}
