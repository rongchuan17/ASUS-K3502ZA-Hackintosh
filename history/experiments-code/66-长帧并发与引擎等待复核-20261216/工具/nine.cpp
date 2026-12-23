#include "ASUSRcsPriSched.hpp"
#include <cstdio>
#include <cassert>
#include <cstring>
using namespace ASUSRcsPriSched;
void run(bool rotate,int mode){
 alignas(64) static unsigned char mem[9][0x4100];memset(mem,0,sizeof(mem));
 unsigned char *ch[64]={};
 uint64_t masks[4]={},*m[4],wait=0;
 int32_t credits[4]={16,4,4,4},cursor[4]={},*c[4],*pos[4],max0=16;
 uint32_t binds[4][64]={}; const volatile uint32_t *bc[4];
 int tier[9]={};
 for(int i=0;i<4;i++){m[i]=masks+i;c[i]=credits+i;pos[i]=cursor+i;bc[i]=binds[i];}
 auto ref=[&](int i,int off)->uint64_t&{return *reinterpret_cast<uint64_t*>(mem[i]+off);};
 for(int i=0;i<9;i++){
  ch[i]=mem[i];tier[i]=i==8?(mode==0||mode==2?0:1):(mode==2?1:0);
  masks[tier[i]]|=1ULL<<i;binds[tier[i]][i]=1;
  ref(i,kChanTailOff)=(mode==3 && i==8)?0:1;
 }
 unsigned last[9]={},gap[9]={},n[9]={},counts[4]={},empty=0,failed=0;
 Service svc{};
 for(unsigned t=1;t<=90000;t++){
  void *el0=nullptr,*el1=nullptr;QueueSamples obs{};
  wait=mode==4 && t<=45000?256:0;
  auto call=[&]()->uint64_t{
   for(int i=0;i<9;i++)if(masks[tier[i]]&(1ULL<<i)){
    assert(!el0 && !(wait&(1ULL<<i)));
    if(mode==5 && i==8)return 0;
    el0=ch[i];n[i]++;
    unsigned g=t-last[i];if(g>gap[i])gap[i]=g;last[i]=t;
    auto &head=ref(i,kChanHeadOff);assert(head!=ref(i,kChanTailOff));
    head=(head+1)&511;
   }
   return 8;
  };
  evalRcsWorkQueuesSingleEl(&el0,&el1,m,pos,c,&max0,ch,wait,0,nullptr,16,call,nullptr,nullptr,nullptr,&obs,&wait,bc,rotate?&svc:nullptr);
  assert(el0&&!el1);
  unsigned placed=0;
  for(int i=0;i<4;i++){counts[i]+=obs.placement[i];placed+=obs.placement[i];}
  assert(placed==1);empty+=obs.emptyPreferred;failed+=obs.failedPreferred;
  for(int i=0;i<9;i++){
   assert(masks[tier[i]]&(1ULL<<i));
   if(el0==ch[i]){assert(obs.placement[tier[i]]);ref(i,kChanTailOff)=(ref(i,kChanHeadOff)+1)&511;}
  }
  if(mode==4 && t<=45000)assert(!n[8]);
 }
 assert(counts[0]+counts[1]==90000);
 if(rotate){assert(svc.placed==90000 && svc.attempts==svc.grants+empty+failed);}
 if(mode==0){for(int i=0;i<9;i++)assert(n[i]==10000 && gap[i]==9);}
 if(mode==1)assert(rotate?(n[8]==10000 && gap[8]==9):n[8]==0);
 if(mode==2)assert(rotate?(n[8]==80000 && gap[8]==2):n[8]==90000);
 if(mode==3 && rotate)assert(empty && !failed && !n[8]);
 if(mode==4 && rotate)assert(n[8]==5000);
 if(mode==5 && rotate)assert(!empty && failed && !n[8]);
 printf("mode=%d rotate=%d tier0=%u tier1=%u probe=%u probe_max_gap=%u peer0=%u peer0_max_gap=%u empty=%u failed=%u\n",mode,rotate,counts[0],counts[1],n[8],gap[8],n[0],gap[0],empty,failed);
}
int main(){for(int i=0;i<6;i++){run(false,i);run(true,i);}}
