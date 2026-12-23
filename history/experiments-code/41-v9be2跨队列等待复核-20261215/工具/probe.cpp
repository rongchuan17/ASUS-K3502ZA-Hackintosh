#include <cstdio>
#include <cassert>
#include <cstring>
#include <map>
#include <utility>
#include <ASUSCrossWait.hpp>
using namespace ASUSCrossWait;
struct Stamp{
 uint64_t time=4751987193000,flags=5ULL<<23,machine=1,accelerator=2,scheduler=3,schedulerVtable=4;
 uint32_t count=64,valid=15;
};
struct Reader {
 std::map<std::pair<uint64_t,uint64_t>,uint64_t> mem;
 unsigned calls=0,fail=0,changes=0;
 Reader(){
  mem[{1,0x28}]=10;mem[{2,0x150}]=11;mem[{11,0x288}]=12;mem[{12,0x38}]=16384;
  for(unsigned i=0;i<2;i++){
   unsigned idx=i?32:28,to=i?28:32;
   mem[{10,8*idx}]=16384+idx*64;mem[{1,0x104+idx*24}]=i?1142929:24574;
   mem[{16384+idx*64,0}]=i?1142928:24573;
   mem[{3,0xca0+(i+1)*8}]=20+i;mem[{20+i,0x28}]=30+i;mem[{30+i,0}]=i+1;
   mem[{20+i,0x3c0}]=1ull<<idx;mem[{20+i,0x240}]=0;
   mem[{16384,(64+idx)*64}]=(uint64_t(to)<<32)|(i?24574u:1142929u);
  }
 }
 template<class T>bool operator()(uint64_t ptr,uint64_t offset,T &val){
  if(++calls==fail)return false;
  auto it=mem.find({ptr,offset});if(it==mem.end())return false;
  val=T(it->second);if(changes && ptr==16384)++it->second;
  return true;
 }
};
int main(){
 Stamp s;assert(!begin(28,3,2));enabled=true;
 for(unsigned i=0;i<64;i++)if(i!=28 && i!=32)assert(!begin(i,3,1));
 Reader rs;Snapshot base{};observe(base,s,4,rs);
 assert(base.lanes[0].valid==15 && base.lanes[1].valid==15);
 assert(base.lanes[0].target==32 && base.lanes[1].target==28);
 assert(base.lanes[0].targetDone==1142928 && base.lanes[1].targetDone==24573);
 for(unsigned i=1;i<=rs.calls;i++){
  Reader r;r.fail=i;Snapshot x{};observe(x,s,4,r);
  assert((x.lanes[0].valid&x.lanes[1].valid)!=15);
 }
 for(unsigned i=0;i<9;i++){
  Reader r;Snapshot x{};Stamp m=s;
  if(i==0)r.changes=1;
  if(i==1)r.mem[{16384,92*64}]=28ull<<32|1;
  if(i==2)r.mem[{16384,92*64}]=32ull<<32;
  if(i==3)r.mem[{16384,92*64}]=64ull<<32|2;
  if(i==4)r.mem[{10,28*8}]=999;
  if(i==5)m.schedulerVtable++;
  if(i==6)m.count=32;
  if(i==7)m.valid=0;
  if(i==8)m.flags=0;
  observe(x,m,4,r);assert(!(x.lanes[0].valid&DescriptorOK));
 }
 Reader r;r.mem[{20,0x3c0}]=0;
 Snapshot stale{};observe(stale,s,4,r);
 assert(stale.lanes[0].valid==15&&!stale.lanes[0].waitMember);
 for(uint32_t i=1;i<=125;i++){
  auto *v=begin(28,3,i);
  assert(v && !v->published && !v->end && !v->before.lanes[0].valid);
  observe(v->before,s,4,r);
  r.mem[{16384+32*64,0}]=1142929;
  observe(v->after,s,4,r);
  finish(*v,i==125?4:3,false);
  assert(v->published==i && v->end==i && v->after.lanes[0].targetDone==1142929);
 }
 for(unsigned j=0;j<16;j++){
  auto &v=buffer.records[j];assert(v.published==v.end && v.end==v.timeoutSeq);
  assert(j<4?v.end==j+1:v.end>=114);
 }
 assert(buffer.next==125 && buffer.records[4].endEpoch==4);
 printf("mock_only calls_per_snapshot=%u read_failures=%u invalid=9 stale=1 windows=125 retained=16 PASS\n",rs.calls,rs.calls);
}
