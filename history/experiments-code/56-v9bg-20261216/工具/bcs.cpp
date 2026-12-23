#include "ASUSBcsCsbSettle.hpp"
#include "ASUSCrossWait.hpp"
#include <cassert>
#include <cstdio>
#include <map>
using namespace ASUSBcsCsbSettle;
struct Stamp {uint32_t count=64,valid=3;uint64_t time=55,flags=5<<23,machine=1,scheduler=2,accelerator=3,schedulerVtable=4;};
int main(){
 for(unsigned j=0;j<6;j++)for(int m=0;m<18;m++){
  unsigned mem[64]={},n=0,reads=0;
  unsigned off=16+2*j,prev=16+2*((j+5)%6);
  mem[prev]=0x60019;mem[prev+1]=Idle;mem[47]=j;
  unsigned lo=Wait,hi=0x30004;
  if(m==0)hi=0x60004;
  if(m==1)lo=Idle;
  if(m==2)hi|=2;
  if(m==3)mem[47]=15;
  if(m==4)mem[prev]=0x60001;
  if(m==5)mem[prev+1]=0;
  if(m==6)hi=0x60000;
  mem[off]=lo;mem[off+1]=hi;
  if(m==7){mem[off]=Complete;mem[off+1]=0x60000;}
  auto p=inspect(m==8?1:2,m!=9,m==10?6:j,lo,hi,[&](unsigned x){
    assert(x<=188 && !(x&3));reads++;return mem[x/4];
  },[&](unsigned us){
    assert(us==1);n++;
    if(m==6)mem[off]=Complete;
    if(m==11)mem[47]=(j+1)%6;
    if(m==12)mem[prev]^=1;
    if(m==13)mem[off+1]=0x80004;
    if(m==14)mem[off]=0;
    if(m==15||m==16){
      if(n==1){if(m==15)mem[off]=Complete;else mem[off+1]=0x60000;}
      if(n==2){mem[off]=Complete;mem[off+1]=0x60000;}
    }
  });
  if(m==6||m==7||m==15||m==16)assert(p.result==1 && n==(m==7?0:m==6?1:2));
  else if(m>=11&&m<=14)assert(p.result==3 && n==1);
  else if(m==17)assert(p.result==2 && n==8);
  else assert(!p.result&&!n);
  if(m==8||m==9||m==10||m==1||m==2)assert(!reads);
  if(m==0)assert(reads==1);
 }
 using namespace ASUSCrossWait;
 assert(!begin(33,1,1));enabled=true;enabled33=true;
 auto *r=begin(33,1,1);assert(r && !begin(34,1,1));
 Stamp s;
 std::map<std::pair<uint64_t,uint64_t>,uint64_t> d{
 {{1,40},5},{{3,0x150},6},{{6,0x288},7},{{7,0x38},8192},
 {{5,33*8},8192+33*64},{{1,0x104+33*24},7853},{{8192+33*64,0},7852},
 {{2,0xcb0},8},{{8,40},9},{{9,0},2},{{8,0x3c0},1ull<<33},{{8,0x240},0},
 {{8192,97*64},(19ull<<32)|50},{{5,19*8},8192+19*64},{{8192+19*64,0},49}};
 auto rd=[&](uint64_t a,uint64_t k,auto &v){auto i=d.find({a,k});if(i==d.end())return false;v=i->second;return true;};
 observe(r->before,s,4,rd,33);
 auto &l=r->before.lanes[1];assert(l.valid==15 && l.sent==7853 && l.done==7852 && l.waitMember && l.target==19 && l.targetDone==49);
 s.count=33;observe(r->after,s,4,rd,33);assert(!r->after.lanes[1].valid);
 finish(*r,1,true);assert(ch33.next==1 && buffer.next==0);
 for(unsigned j=2;j<=30;++j){auto *t=begin(33,1,j);finish(*t,1,true);}
 assert(ch33.records[0].end==1 && ch33.records[5].end==30 && buffer.next==0);
 auto *t=begin(32,1,31);finish(*t,1,false);assert(buffer.next==1&&ch33.next==30);
 puts("108 BCS cases, split words, pointer movement, invalid modes, one read fast path, channel 33 separate history and bounds OK");
}
