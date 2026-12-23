#include "ASUSRcsPriSched.hpp"
#include <cassert>
#include <cstdio>
#include <cstring>
using namespace ASUSRcsPriSched;
alignas(64) static uint8_t buf[3][0x4100];
static AsusQ5::Trace trace{};
static uint64_t q5[2051],q6[2050];
int main(){
 for(unsigned i=0;i<4096;i++){
  memset(buf,0,sizeof buf);
  unsigned mode=i%10;
  uint8_t *ch[64]={nullptr,mode==4?nullptr:buf[1],buf[2]};
  uint64_t mask[4]={mode==0?0u:2u,0,4,0},*m[4];
  int32_t cur[4]={},credit[4]={mode==3?0:16,0,4,0},*c[4],*d[4],max=16;
  bool thr[4]={mode==2};uint64_t wait=mode==1?2:0;
  for(int j=0;j<4;j++){m[j]=mask+j;c[j]=cur+j;d[j]=credit+j;}
  *(uint64_t*)(buf[1]+kChanTailOff)=mode==5?0:1;
  *(uint64_t*)(buf[2]+kChanTailOff)=1;
  if(mode==6)*(uint32_t*)(buf[1]+kChanItemFlagsOff)=8;
  void* e=nullptr,*e1=nullptr;
  AsusQ5::Choice choice{};choice.startNs=1000000000ULL+i*100000ULL;
  auto call=[&]()->uint64_t{
   if(mask[0] && mode==7){wait=2;return 0;}
   e=buf;return 1;
  };
  evalRcsWorkQueuesSingleEl(&e,&e1,m,c,d,&max,ch,wait,0,thr,16,call,nullptr,nullptr,nullptr,nullptr,&wait,nullptr,&choice);
  assert(e&&((choice.value&63)==(mode>=8?1:2)));
  unsigned expected[]={0,2,4,0,64,128,256,512|1024|8|16|32,512,512};
  assert(choice.state==(expected[mode]|(mode?1:0)|(mode==3?0:15<<12)));
  uint64_t elapsed=i==4095?70000:42;
  trace.append(choice,choice.startNs+1000*elapsed);
 }
 trace.snapshot(q5);trace.snapshotDetails(q6);q5[2050]=1600000000ULL;
 assert(fwrite(q5,sizeof q5,1,stdout)==1&&fwrite(q6,sizeof q6,1,stdout)==1);
}
