#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <random>
#include "ASUSRcsPriSched.hpp"
static int gXeSingleEl=1,gXeAsyncIdle=1,gXeAsyncCcs=1,gXeAsyncMedia=1,gXePriBoost;
static uint32_t gXeSingleElBlocks,gXeRcsEl1Seen,gXeWaitPriWins;
static int item;
struct alignas(8) Image {
 uint8_t cs[0x1c10],ctx[64][128],work[64][8],desc;
 template<class T>T& at(int pos){return *reinterpret_cast<T*>(cs+pos);}
 uint64_t& wait(){return at<uint64_t>(0x3c0);}
 int32_t& cursor(){return at<int32_t>(0x384);}
 void*& slot(){return at<void*>(0x30+16*(1-at<uint32_t>(0x50)));}
 void init(){
  at<uint8_t*>(0x28)=&desc;
  for(int i=0;i<64;i++){
   at<uint8_t*>(0x1400+32*i)=work[i];*reinterpret_cast<uint8_t**>(work[i])=ctx[i];
  }
 }
} im{};
struct Plan {uint64_t mask,add,target; int cursor;bool clear,rotate,boost;uint8_t engine,bank;};
struct Result {
 uint64_t mask,seen,selected,ret;int cursor,n,promoted;
 bool same(const Result &o)const{return mask==o.mask&&seen==o.seen&&selected==o.selected&&ret==o.ret&&cursor==o.cursor&&n==o.n&&promoted==o.promoted;}
};
static Plan u;
static Result trace;
static uint64_t native(void*state,const bool*th,bool x,bool y){
 assert(state==im.cs&&th&&*th==false&&x&&!y);
 uint64_t b=im.wait();assert(b&&!(b&(b-1))&&!(trace.seen&b));
 trace.seen|=b;++trace.n;assert(trace.n<=64);
 if(b&u.target){im.slot()=&item;trace.selected=b;}
 else{
  if(u.clear)im.wait()=0;
  if(trace.n==1)im.wait()|=u.add;
  if(u.rotate)im.cursor()=int((uint32_t(im.cursor())+11u)&63u);
 }
 return 100+trace.n;
}
#define FunctionCast(x,y) native
namespace Before {
#include "before-wait.inc"
}
namespace After {
#include "after-wait.inc"
}
static Result run(bool alt){
 im.wait()=u.mask;im.cursor()=u.cursor;im.desc=u.engine;
 im.at<uint32_t>(0x50)=u.bank;im.slot()=nullptr;
 gXePriBoost=u.boost;trace={};gXeSingleElBlocks=gXeRcsEl1Seen=gXeWaitPriWins=0;bool th=false;
 trace.ret=(alt?After::xeEvalWait:Before::xeEvalWait)(im.cs,&th,true,false);
 trace.mask=im.wait();trace.cursor=im.cursor();trace.promoted=gXeWaitPriWins;
 assert(gXeSingleElBlocks==!!trace.selected&&!gXeRcsEl1Seen);
 return trace;
}
static Result oracle(){
 Result z{};z.mask=u.mask;z.cursor=u.cursor;
 for(int i=0;i<64;i++){
  int c=z.cursor>=0&&z.cursor<64?z.cursor:0, pick=-1,rr=-1;
  for(int j=0;j<64;j++){
   int p=(c+j)%64;
   if(!(z.mask&~z.seen&(1ULL<<p)))continue;
   if((z.seen&~u.mask) && !(u.mask&(1ULL<<p)))continue;
   if(rr<0)rr=p;
   if(pick<0||(u.boost&&im.ctx[p][0x78]<im.ctx[pick][0x78]))pick=p;
  }
  if(pick<0)break;
  uint64_t b=1ULL<<pick;z.seen|=b;++z.n;z.ret=100+z.n;
  if(b&u.target){
   z.selected=b;z.promoted=pick!=rr;
   for(int j=1;j<64;j++)if(z.mask&(1ULL<<((pick+j)%64))){z.cursor=(pick+j)%64;break;}
   break;
  }
  if(u.clear)z.mask&=~b;
  if(i==0)z.mask|=u.add;
  if(u.rotate)z.cursor=int((uint32_t(z.cursor)+11u)&63u);
 }
 return z;
}
int main(){
 im.init();
 u={3,4,4,0,true,false,false,1,0};
 auto old=run(false),updated=run(true);assert(!old.selected&&updated.selected==4&&updated.same(oracle()));
 printf("late ready: old calls=%d selected=%llu new calls=%d selected=%llu\n",old.n,old.selected,updated.n,updated.selected);
 u={3,~0ULL,0,0,false,false,true,1,1};auto dense=run(true);assert(dense.n==3&&dense.mask==~0ULL);
 u={3,12,8,0,true,false,false,1,0};
 auto partial=run(true);assert(partial.n==3&&!partial.selected&&partial.mask==8);
 u.mask=partial.mask|16;u.add=0;
 auto next=run(true);assert(next.selected==8);
 puts("two arrivals: second retained; selected with next simulated dispatch");
 std::mt19937_64 rnd(0x390);
 unsigned stable=0,changed=0,found=0,lost=0,max=0;
 for(unsigned i=0;i<48000;i++){
  for(int j=0;j<64;j++)im.ctx[j][0x78]=rnd()%8;
  uint64_t m=(i%2?rnd()&rnd()&rnd():rnd()&31ULL)|3;
  uint64_t add=i%3?((i%7?1ULL<<(rnd()%64):rnd())&~m):0;
  u={m,add,(i%4==0)?rnd():add,int(rnd()%69)-3,!!(i&2),!!(i&4),!!(i&8),uint8_t(i%6),uint8_t(i%2)};
  if(i%97==0)u.cursor=INT32_MAX;
  auto x=run(false),y=run(true);assert(y.same(oracle()));
  assert(y.n<=__builtin_popcountll(m)+1);
  assert(__builtin_popcountll(y.seen&~m)<=1);
  // The fixture injects new work only if the first native attempt misses.
  const uint64_t actuallyAdded=(y.n==1 && y.selected)?0:add;
  assert(!((m|actuallyAdded)&~y.seen&~y.mask));
  if(!add){stable++;assert(y.same(x));}
  if(!y.same(x))changed++;
  found+=!x.selected&&!!y.selected;lost+=!!x.selected&&!y.selected;
  if((unsigned)y.n>max)max=y.n;
 }
 assert(!lost&&found&&changed);
 printf("cases=48000 stable=%u differing=%u newly_selected=%u lost=%u max_random=%u two_to_dense=3\n",stable,changed,found,lost,max);
}
