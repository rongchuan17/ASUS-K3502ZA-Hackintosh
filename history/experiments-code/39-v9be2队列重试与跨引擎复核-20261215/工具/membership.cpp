#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <random>
#define ASUSRcsPriSched Orig
#include "ASUSRcsPriSched.hpp"
#undef ASUSRcsPriSched
#define ASUSRcsPriSched Retry
#include "../候选/kernel-retry39/source/ASUSRcsPriSched.hpp"
#undef ASUSRcsPriSched
#include "../候选/kernel-rotate39/source/ASUSRcsPriSched.hpp"
using namespace ASUSRcsPriSched;
using U=uint64_t;
struct alignas(64) Ring{uint8_t data[0x4080];} rings[64];
static uint8_t *channels[64];
static int marker;
struct Plan{
 U add,block,release,active;int dest,fill;bool clear,rotate;
};
struct State {
 U mask[4],wait;int32_t cursor[4],credits[4];
 U seen[4],hash,status;
 int called,multi,blocked,duplicates,selected;
};
static void change(State &s,const Plan &p,int tier,U bit){
 if(p.clear)s.mask[tier]&=~bit;
 if(s.called==1){s.mask[p.dest]|=p.add;s.wait=(s.wait|p.block)&~p.release;}
 if(p.rotate)s.cursor[tier]=int((uint32_t(s.cursor[tier])+15u)&63u);
}
static void visit(State &s,int tier,U bit){
 if(s.seen[tier]&bit)s.duplicates++;
 if(s.wait&bit)s.blocked++;
 s.seen[tier]|=bit;s.hash=s.hash*7919+bit+tier;++s.called;
}
template<int which>static State run(State s,const Plan &p){
 U *mask[4];int32_t *cursor[4],*credits[4];
 for(int i=0;i<4;i++){mask[i]=s.mask+i;cursor[i]=s.cursor+i;credits[i]=s.credits+i;}
 void *e0=nullptr,*e1=nullptr;int32_t cap=16;bool thr[4]={};
 auto native=[&]()->U{
  int visible=0,tier=-1;U bit=0;
  for(int j=0;j<4;j++)if(s.mask[j]){
   visible+=__builtin_popcountll(s.mask[j]);
   if(tier<0){tier=j;bit=s.mask[j]&-s.mask[j];}
  }
  if(visible!=1){++s.multi;assert(which==0);}
  if(!visible)return 0;
  visit(s,tier,bit);assert(s.called<=256);
  if(s.called==p.fill){s.selected=1+tier*64+__builtin_ctzll(bit);e0=&marker;}
  else change(s,p,tier,bit);
  return 90+s.called;
 };
 #define ARGS &e0,&e1,mask,cursor,credits,&cap,channels,s.wait,0,thr,16,native,nullptr,nullptr,nullptr
 if constexpr(which==0)s.status=Orig::evalRcsWorkQueuesSingleEl(ARGS);
 if constexpr(which==1)s.status=Retry::evalRcsWorkQueuesSingleEl(ARGS,nullptr,&s.wait);
 if constexpr(which==2)s.status=evalRcsWorkQueuesSingleEl(ARGS,nullptr,&s.wait);
 assert(!e1);
 return s;
}
static State oracle(State s,const Plan &p){
 for(int pass=0;pass<2;pass++)for(int j=0;j<4;j++){
  if((s.credits[j]>0)!=(pass==0))continue;
  U tried=0;
  for(int i=0;i<64;i++){
   int c=s.cursor[j]>=0&&s.cursor[j]<64?s.cursor[j]:0;
   U ready=s.mask[j]&~s.wait;
   int num=-1;
   for(int offset=0;offset<64;offset++)if((ready&~tried)&(1ULL<<((c+offset)%64))){num=(c+offset)%64;break;}
   if(num<0)break;
   U bit=1ULL<<num;tried|=bit;
   if(!(p.active&bit))continue;
   visit(s,j,bit);
   if(s.called==p.fill){
    s.selected=1+j*64+num;s.status=90+s.called;
    for(int k=1;k<64;k++)if(ready&(1ULL<<((num+k)%64))){s.cursor[j]=(num+k)%64;break;}
    return s;
   }
   change(s,p,j,bit);
  }
 }
 return s;
}
static bool equal(const State&x,const State&y){
 return !memcmp(x.mask,y.mask,sizeof(x.mask))&&!memcmp(x.seen,y.seen,sizeof(x.seen))&&
 !memcmp(x.cursor,y.cursor,sizeof(x.cursor))&&!memcmp(x.credits,y.credits,sizeof(x.credits))&&
 x.wait==y.wait&&x.called==y.called&&x.selected==y.selected&&x.hash==y.hash&&x.status==y.status&&
 x.multi==y.multi&&x.blocked==y.blocked&&x.duplicates==y.duplicates;
}
static void init(U active){
 for(int j=0;j<64;j++){
  uint8_t *ch=rings[j].data;channels[j]=ch;
  *reinterpret_cast<U*>(ch+kChanTailOff)=(active>>j)&1;
  *reinterpret_cast<uint32_t*>(ch+kChanItemFlagsOff)=0;
 }
}
int main(){
 State x{};x.mask[0]=3;x.credits[0]=16;
 Plan p{0,0,0,~0ULL,0,2,true,false};init(p.active);
 auto before=run<0>(x,p);auto after=run<2>(x,p);
 printf("clear: old=%llu new=%llu\n",before.mask[0],after.mask[0]);
 assert(before.mask[0]==3&&after.mask[0]==2);
 p.clear=false;p.add=4;
 assert(run<0>(x,p).multi==1&&!run<2>(x,p).multi);
 p.add=0;p.block=2;
 assert(run<0>(x,p).blocked==1&&!run<2>(x,p).selected);
 x.wait=2;p.block=0;p.release=2;
 assert(!run<0>(x,p).selected&&run<2>(x,p).selected==2);
 x={};x.credits[0]=16;for(auto &v:x.mask)v=~0ULL;
 p={0,0,0,~0ULL,0,0,false,true};
 assert(run<2>(x,p).called==256);
 std::mt19937_64 g(39);
 int changed=0,multi=0,blocked=0,stable=0,diff=0,activeMax=0;
 for(int i=0;i<50000;i++){
  x={};for(int j=0;j<4;j++){
   x.mask[j]=g()&g()&g();x.credits[j]=int(g()%5)-1;
   x.cursor[j]=i%47?int(g()%73)-4:INT32_MIN;
  }
  x.wait=g()&g();
  p={g()&g()&g(),g()&g(),g()&g(),g(),int(g()%4),int(g()%9),bool(i%2),bool(i&2)};
  if(i%5==0){p.clear=false;p.add=p.block=p.release=0;stable++;}
  init(p.active);
  auto ref=oracle(x,p),v=run<0>(x,p),u=run<1>(x,p),w=run<2>(x,p);
  assert(equal(u,ref)&&equal(w,ref)&&!w.multi&&!w.blocked&&!w.duplicates);
  if(i%5==0)assert(equal(v,w));
  changed+=!equal(v,w);multi+=v.multi>0;blocked+=v.blocked>0;diff+=v.selected!=w.selected;
  if(w.called>activeMax)activeMax=w.called;
  for(int j=0;j<64;j++)assert(!*reinterpret_cast<uint32_t*>(channels[j]+kChanItemFlagsOff));
 }
 printf("matrix=50000 stable=%d changed=%d old_multi=%d old_blocked=%d selected_diff=%d new_multi=0 new_blocked=0 new_duplicate=0 max_random=%d max_dense=256\n",stable,changed,multi,blocked,diff,activeMax);
}
