#include <cstdint>
#include <cstdio>
#include <random>
#include <cassert>
#include <cstring>
static int gXeSingleEl=1,gXeAsyncIdle=1,gXeAsyncCcs=1,gXeAsyncMedia=1;
static uint32_t gXeSingleElBlocks=0;
struct alignas(8) Stream {
 uint8_t pad[0x28]; uint8_t *desc; void *slots[4]; uint32_t bank;
 uint8_t pad2[0x240-0x54]; uint64_t work;
 uint8_t pad3[0x380-0x248]; int32_t cursor;
 uint8_t pad4[0x3c0-0x384]; uint64_t wait;
};
static_assert(sizeof(Stream)==0x3c8);
struct Trace {
 uint64_t seen,duplicates,multi; int calls; int fill; uint64_t inject; unsigned action;
};
static Trace tr;
static int token;
static uint64_t native(void *v,uint32_t *o,uint32_t flags,const bool *th){
 auto &s=*static_cast<Stream *>(v);
 assert(*o==17 && flags==64 && th && !th[0]);
 ++tr.calls;assert(tr.calls<=64);
 uint64_t live=s.work & ~s.wait;
 if(live&(live-1))tr.multi++;
 tr.duplicates|=tr.seen & live;tr.seen|=live;
 if(tr.calls==tr.fill)s.slots[(1-s.bank)*2]=&token;
 else{
  if(tr.action&1)s.work&=~live;
  if(tr.action&2)s.wait|=live;
  if(tr.action&4)s.work|=tr.inject;
  if(tr.action&8)s.wait&=~tr.inject;
  if(tr.action&16)s.cursor=(s.cursor+19)&63;
  if(tr.action&32)s.wait|=tr.inject;
 }
 return 100+tr.calls;
}
#define FunctionCast(method,original) native
namespace Original {
#include "orig.inc"
}
namespace Lab {
#include "lab.inc"
}
struct Result {Stream s;Trace t;uint64_t status;uint32_t blocks;};
static Result run(Stream s,Trace init,int mode){
 tr=init;gXeSingleElBlocks=0;
 uint32_t o=17;bool th=false;uint64_t v=0;
 if(mode==0)v=Original::xeEvalWorkQueues(&s,&o,64,&th);
 else if(mode==1)v=Lab::xeEvalWorkQueues(&s,&o,64,&th);
 else{
  // Independent oracle. Walk channel numbers arithmetically, keeping the full state.
  for(int n=0;n<64;n++){
   uint64_t active=s.work&~s.wait;
   if(!(active&~tr.seen))break;
   int c=(s.cursor>=0&&s.cursor<64)?s.cursor:0;
   while(!((active&~tr.seen)&(1ULL<<c)))c=(c+1)%64;
   uint64_t bit=1ULL<<c;
   ++tr.calls;tr.seen|=bit;v=100+tr.calls;
   if(tr.calls==tr.fill){
    s.slots[(1-s.bank)*2]=&token;gXeSingleElBlocks++;
    if(active!=bit){do{c=(c+1)%64;}while(!(active&(1ULL<<c)));s.cursor=c;}
    break;
   }
   if(tr.action&1)s.work&=~bit;
   if(tr.action&2)s.wait|=bit;
   if(tr.action&4)s.work|=tr.inject;
   if(tr.action&8)s.wait&=~tr.inject;
   if(tr.action&16)s.cursor=(s.cursor+19)&63;
   if(tr.action&32)s.wait|=tr.inject;
  }
 }
 return {s,tr,v,gXeSingleElBlocks};
}
static bool same(const Result& x,const Result& y){
 return x.s.work==y.s.work&&x.s.wait==y.s.wait&&x.s.cursor==y.s.cursor&&
 x.s.bank==y.s.bank&&!memcmp(x.s.slots,y.s.slots,sizeof(x.s.slots))&&x.t.seen==y.t.seen&&
 x.t.calls==y.t.calls&&x.t.multi==y.t.multi&&x.t.duplicates==y.t.duplicates&&x.status==y.status&&x.blocks==y.blocks;
}
int main(){
 uint8_t eng=1;Stream s{};s.desc=&eng;s.work=3;
 Trace u{0,0,0,0,2,4,1};
 auto x=run(s,u,0),y=run(s,u,1);
 assert(x.s.work==3&&y.s.work==2&&same(y,run(s,u,2)));
 printf("clear first then fill second: orig=%llu lab=%llu\n",x.s.work,y.s.work);
 u.action=4;x=run(s,u,0);y=run(s,u,1);
 assert(x.t.multi==1&&!y.t.multi&&same(y,run(s,u,2)));
 printf("append third: original multi-visible=%llu lab=%llu\n",x.t.multi,y.t.multi);
 std::mt19937_64 gen(5943);
 int normal=0,dyn=0,diff=0,badvis=0,pass=0;
 for(int i=0;i<120000;i++){
  eng=i%6;s={};s.desc=&eng;s.work=gen();s.wait=gen();s.bank=i&1;s.cursor=int(gen()%69)-2;
  if(i%9==0){s.work=~0ULL;s.wait=0;}
  if(i%7==0){s.work=3ULL<<(gen()%63);s.wait=0;}
  if(__builtin_popcountll(s.work&~s.wait)<2){i--;continue;}
  u={0,0,0,0,i%67,1ULL<<(gen()%64),static_cast<unsigned>(i%3==0?0:gen()%64)};
  x=run(s,u,0);y=run(s,u,1);
  assert(same(y,run(s,u,2))&&!y.t.multi&&!y.t.duplicates);
  if(!(u.action&~16u)){normal++;assert(same(x,y));}
  else {dyn++;diff+=!same(x,y);badvis+=!!x.t.multi;}
 }
 for(eng=0;eng<7;eng++)for(int b=0;b<2;b++)for(int busy=0;busy<2;busy++)for(int active=0;active<2;active++)for(int m=0;m<4;m++){
  gXeSingleEl=active;s={};s.desc=&eng;s.bank=b;s.work=m==3?~0ULL:m;
  if(busy)s.slots[(1-b)*2]=&token;
  u={0,0,0,0,1,0,0};assert(same(run(s,u,0),run(s,u,1)));pass++;
 }
 printf("PASS unchanged=%d dynamic=%d original_differences=%d original_multi_visible=%d bypass_or_busy=%d\n",normal,dyn,diff,badvis,pass);
}
