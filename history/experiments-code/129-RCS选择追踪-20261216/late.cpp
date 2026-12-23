#include <initializer_list>
#include "original.hpp"
#include "ASUSRcsPriSched.hpp"
#include <cassert>
#include <cstdio>
using namespace ASUSRcsPriSched;
alignas(64) uint8_t buf[64][0x4100];
uint64_t& head(int j){return *(uint64_t*)(buf[j]+kChanHeadOff);}
uint64_t& tail(int j){return *(uint64_t*)(buf[j]+kChanTailOff);}
template<bool updated> int trial(int a,int b,int h,int mode){
 uint8_t *ch[64];for(int i=0;i<64;i++)ch[i]=buf[i];
 uint64_t mask[4]={~0ULL},*m[4];int32_t cur[4]={a},cr[4]={16,4},*c[4],*d[4],max=16;
 for(int i=0;i<4;i++){m[i]=mask+i;c[i]=cur+i;d[i]=cr+i;}
 head(a)=h;tail(a)=(h+3)&511;head(b)=tail(b)=h;
 if(mode==2)tail(b)=(h+1)&511;
 if(mode==3){mask[0]^=1ULL<<b;mask[1]=1ULL<<b;}
 if(mode==4)tail(a)=(h+1)&511;
 auto &flags=*(uint32_t*)(buf[a]+h*kChanItemStride+kChanItemFlagsOff);
 flags=mode==5?4:0;
 int result=-1;
 for(int it=0;it<2;it++){
  if(it)tail(b)=(h+1)&511;
  uint64_t wait=mode==1&&it?1ULL<<b:0;
  void *e=nullptr,*e1=nullptr;
  auto call=[&]()->uint64_t{
   auto x=mask[0]|mask[1];assert(x&&!(x&(x-1)));
   result=__builtin_ctzll(x);assert(result==a||result==b);
   head(result)=(head(result)+1)&511;e=buf[result];return 1;
  };
#define ARGS &e,&e1,m,c,d,&max,ch,wait,0,nullptr,16,call,nullptr,nullptr,nullptr
  if constexpr(updated){
   AsusQ5::Choice choice{};
   evalRcsWorkQueuesSingleEl(ARGS,nullptr,nullptr,nullptr,&choice);
   auto v=choice.value;
   assert(int(v&63)==result);
   if(!it){
    assert(bool(v&(1<<18))==(mode!=4&&mode!=5));
    assert(bool(v&(1<<19))==(mode!=2));
    assert(int((v>>12)&63)==(mode==2?b:a));
   }
  }
  else Original::evalRcsWorkQueuesSingleEl(ARGS);
  assert(e&&!e1&&(mask[0]|mask[1])==~0ULL);
  if(!it)assert(result==a);
 }
 flags=0;head(a)=tail(a)=head(b)=tail(b)=0;return result;
}
int main(){
 for(int mode=0;mode<6;mode++){
  int n=0,diff=0;
  for(int a=0;a<64;a++)for(int b=0;b<64;b++)if(a!=b)for(int h:{0,1,509,510,511}){
   int x=trial<false>(a,b,h,mode),y=trial<true>(a,b,h,mode);
   assert(x==((mode==2||mode==4)?b:a));
   assert(y==x);
   diff+=x!=y;n++;
  }
  printf("mode %d cases %d changed %d\n",mode,n,diff);
 }
}
