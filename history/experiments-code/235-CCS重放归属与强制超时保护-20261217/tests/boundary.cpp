#include <cassert>
#include <cstdint>
#include <cstdio>
#include <thread>
#include "ASUSSharedResetOrder.hpp"
using namespace ASUSSharedResetOrder;
struct S{uint32_t valid,currentBank,flag1c3c;uint64_t streamer,slots[4];};
struct H{uint32_t target,value;};
static S sample(unsigned bank,unsigned mask,uint64_t stream){
 S s{1,bank,1,stream,{}};
 for(int i=0;i<4;i++)s.slots[i]=(mask&(1<<i))?1234u+stream+i:0u;
 return s;
}
int main(){
 unsigned allowed=0;
 for(unsigned i=0;i<3;i++)for(unsigned j=0;j<3;j++)
 for(unsigned m=0;m<16;m++)for(unsigned n=0;n<16;n++)
 for(unsigned f=0;f<4;f++)for(unsigned k=0;k<4;k++){
  auto c=sample(i,m,11),r=sample(j,n,12);
  c.flag1c3c=f;r.flag1c3c=k;
  Window w{};w.acc=1;w.mmio=2;w.ctx=3;w.list=4;w.scheduler=5;
  uint32_t src[32]={0x40004000};src[9]=0x8000;
  bool ok=prepare(w,c,r,0x40005000,src);
  bool expect=i<2&&j<2&&m==(1u<<(2*i))&&n==(1u<<(2*j))&&k==1&&f==1;
  assert(ok==expect);
  if(ok)allowed++;
 }
 assert(allowed==4);
 Gate gate{};
 assert(!gate.enter(0)&&gate.enter(42)&&!gate.enter(42));
 gate.window.stage=Armed;
 std::thread worker([&](){for(unsigned n=0;n<100000;n++){
   assert(!gate.current(43)&&!gate.enter(43)&&gate.leave(43)==Legacy);
 }});worker.join();
 assert(gate.leave(42)==Armed&&!gate.current(42)&&gate.window.stage==Legacy);
 for(int variant=0;variant<14;variant++){
  Window w{};w.acc=1;w.mmio=2;w.ctx=3;w.list=4;w.scheduler=5;
  uint32_t src[32]={0x40004000};src[9]=0x8000;
  assert(prepare(w,sample(0,1,11),sample(0,1,12),0x40005000,src));
  unsigned wr=0,rd=0;
  auto check=[&](){return variant!=1;};
  auto read=[&](uint32_t r)->uint32_t{
   if(r==0x941c)return variant==2?2:0;
   if(r==0x1a080)return variant==3?0:0x40005000;
   if(r==0x2080){rd++;return variant==4?UINT32_MAX:(variant==5&&rd==2?0x40004000:0);}
   assert(r==0x229c);return variant==6?UINT32_MAX:variant==7?0:0x8000;
  };
  auto write=[&](){wr++;assert(w.stage==Writing);return H{src[0],variant==8?0:src[0]};};
  beforeReplay(w,variant==9?0:1,variant==10?2:5,variant==11?0:3,check,read,write);
  beforeReplay(w,1,5,3,check,read,write);
  const bool expected=variant==0||(variant>=6&&variant<=8)||variant>=12;
  assert(wr==(expected?1u:0u)&&wrote(w.stage)==expected);
  assert(!restored(w.stage,src[0],0)&&!restored(w.stage,src[0],UINT32_MAX));
  if(variant==0)assert(finish(w.stage,src[0],0)==ChangedAfterReplay);
 }
 puts("PASS 36864 paired bank/slot/flag combinations, contention, double read, reentry, readback");
}
