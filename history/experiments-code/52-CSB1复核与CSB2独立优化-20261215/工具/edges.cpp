#include <cassert>
#include <cstdio>
#include <cstring>
#include <cstdint>
#include <map>
#include "ASUSRcsCsbSettle.hpp"
#include "ASUSRcsPeer.hpp"
#include "ASUSStrandedChannelDiag.hpp"
#include "ASUSCrossWait.hpp"
static void checkPoll(){
 using namespace ASUSRcsCsbSettle;
 for(unsigned j=0;j<6;j++){
  for(int m=0;m<15;m++){
   uint32_t mem[64]={},n=0,reads=0,lo=Idle,hi=1914<<15;
   const auto off=16+j*2,prev=16+((j+5)%6)*2;
   mem[prev]=(1910<<15)|1;mem[prev+1]=Idle;mem[off]=lo;mem[off+1]=hi;mem[47]=j;
   if(m==1)mem[off+1]=1910<<15;
   if(m==2)mem[prev]=hi|1;
   if(m==3)mem[prev+1]=1;
   if(m==4)mem[47]=(j+1)%6;
   if(m==5)lo|=4;
   if(m==6)hi|=4;
   if(m==13)mem[prev]=1;
   auto p=inspect(m==7,m!=8,m==9?6:j,lo,hi,[&](unsigned x){
    assert(x<=0xbc && !(x&3));reads++;
    return mem[x/4];
   },[&](unsigned x){
    n+=x;assert(n<=8);
    if(m==10)mem[47]=(j+1)%6;
    if(m==11)mem[off+1]=1912<<15;
    if(m==12)mem[prev]=0;
    if(m==14)mem[off]|=4;
   });
   if(m==0)assert(p.result==Unchanged && n==8);
   else if(m==1)assert(p.result==Matched && !n);
   else if(m==10 || m==11 || m==12 || m==14)assert(p.result==Moved && n==1);
   else assert(!p.result && !n);
   if(m>=5 && m<=9)assert(!reads);
  }
 }
}
struct Stamp{uint64_t time=44,flags=0,machine=1,accelerator=10,scheduler=2,schedulerVtable=3;uint32_t count=64;};
static void checkPeer(){
 using namespace ASUSRcsPeer;
 Stamp s;
 ASUSCrossWait::Lane l{15,835143,835142,1,1,8,1078722,1078721};
 std::map<std::pair<uint64_t,uint64_t>,uint64_t> a{
  {{1,0x28},3},{{3,64},4},{{1,0x104+24*8},1078722},{{4,0},1078721},
  {{2,0xca0},5},{{5,0x28},6},{{6,0},0},{{5,0x3c0},0},{{5,0x240},256},
  {{2,0x480},0},{{2,0x600},256},{{2,0x780},0},{{2,0x900},0},
  {{2,0xaa0+64},7},{{7,0x4040},511},{{7,0x4048},0},
  {{5,0x68},8},{{5,0x1c04},3},{{8,0xbc},3},{{8,0x58},0x3ff8000},
  {{8,0x5c},0x3bd0000},{{8,0x50},0x3bb0001},{{8,0x54},0x3ff8000}};
 int reads=0;
 auto read=[&](uint64_t obj,uint64_t off,auto &v){
  ++reads;auto i=a.find({obj,off});if(i==a.end())return false;
  v=i->second;return true;
 };
 View v{};observe(v,s,l,read);
 assert(v.valid==31 && v.target==8 && v.sent==1078722 && v.done==1078721 && v.tiers==2 && v.tail==0 && v.head==511 && v.hi==0x3bd0000);
 a.erase({8,0x5c});v={};observe(v,s,l,read);assert(v.valid==15);
 l.targetDone++;v={};observe(v,s,l,read);assert(v.valid==14);
 reads=0;s.flags=128;v={};observe(v,s,l,read);assert(!v.valid && !reads);
 s.flags=0;l.target=32;observe(v,s,l,read);assert(!v.valid && !reads);
 l.target=8;l.waitMember=0;observe(v,s,l,read);assert(!reads);
 assert(!begin(32,1));enabled=true;assert(!begin(28,1));
 for(unsigned j=0;j<8;j++){auto *r=begin(32,1);assert(r);finish(*r,1);assert(r->end==j+1);}
 assert(!begin(32,1));
 ASUSStrandedChannelDiag::Observation o{7276483643817ULL,32,2,835143,835142,1,1,1,0,1,1,8,1078722,1078721,0,465,465,0,15};
 ASUSStrandedChannelDiag::State state{};
 assert(ASUSStrandedChannelDiag::decideWakeKind(o,state)==0);
}
int main(){checkPoll();checkPeer();puts("90 slot/boundary cases OK. Timeout peer, nofault, invalidation, capacity, unsatisfied 32->8 no wake OK");}
