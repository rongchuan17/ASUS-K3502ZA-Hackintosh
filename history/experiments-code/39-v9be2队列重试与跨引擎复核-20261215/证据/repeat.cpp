#include <cstdio>
#include <random>
#include <cassert>
#include <cstring>
#include <cstdint>
#include <time.h>
#include <algorithm>
#define ASUSRcsPriSched Original
#include "ASUSRcsPriSched.hpp"
#undef ASUSRcsPriSched
#include "/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/39-v9be2队列重试与跨引擎复核-20261215/候选/kernel-rotate39/source/ASUSRcsPriSched.hpp"
using namespace ASUSRcsPriSched;
struct alignas(64) Buf { uint8_t v[0x4080]; };
struct Model {
 uint64_t masks[4],wait;int32_t cursor[4],credits[4],cap;
 bool thr[4];void *e0,*e1;uint8_t *ch[64];
 uint32_t all,rcs,dual;QueueSamples n;
 uint64_t fingerprint;int calls,fill;uint64_t ret;
};
static Buf buffers[64];
static int marker;
template<bool alt>
__attribute__((noinline)) static void test(Model& m){
 uint64_t*mask[4];int32_t*cursor[4],*credits[4];
 for(int j=0;j<4;j++){mask[j]=m.masks+j;cursor[j]=m.cursor+j;credits[j]=m.credits+j;}
 auto cb=[&]()->uint64_t{
   ++m.calls;
   for(int j=0;j<4;j++){
     m.fingerprint=m.fingerprint*129+m.masks[j];
     if(!m.thr[j]&&m.masks[j]){
       if(m.calls==m.fill)m.e0=&marker;
       else m.cursor[j]=(uint32_t(m.cursor[j])+13u)&63u;
     }
   }
   return 42+m.calls;
 };
 #define ARGS &m.e0,&m.e1,mask,cursor,credits,&m.cap,m.ch,m.wait,2,m.thr,16,cb,&m.all,&m.rcs,&m.dual
 if constexpr(alt)m.ret=evalRcsWorkQueuesSingleEl(ARGS,&m.n,&m.wait);
 else{Original::QueueSamples n{};m.ret=Original::evalRcsWorkQueuesSingleEl(ARGS,&n);memcpy(&m.n,&n,sizeof(n));}
}
static uint64_t getflags(int i){return *reinterpret_cast<uint32_t*>(buffers[i].v+kChanItemFlagsOff);}
static void set(int i,bool active,unsigned flags){
 *reinterpret_cast<uint64_t*>(buffers[i].v+kChanTailOff)=active;
 *reinterpret_cast<uint32_t*>(buffers[i].v+kChanItemFlagsOff)=flags;
}
static void verify(){
 std::mt19937_64 g(3491);
 unsigned long long probes=0;
 for(int i=0;i<60000;i++){
  Model x{};x.wait=g();x.fill=i%9;
  for(int j=0;j<4;j++){x.masks[j]=g();x.cursor[j]=int(g()%71)-4;x.credits[j]=int(g()%6)-1;x.thr[j]=(g()%7==0);}
  if(i%10==0)x.cursor[0]=(i%20)?INT32_MIN:INT32_MAX;
  if(i%17==0)x.e0=&marker;
  uint32_t fl[64]={};
  for(int j=0;j<64;j++){
   x.ch[j]=g()%31?buffers[j].v:nullptr;
   fl[j]=g()%2?0:4;set(j,(g()%17)==0,fl[j]);
  }
  Model y=x;test<false>(x);
  for(int j=0;j<64;j++)assert(getflags(j)==fl[j]);
  test<true>(y);
  for(int j=0;j<64;j++)assert(getflags(j)==fl[j]);
  assert(x.ret==y.ret&&x.fingerprint==y.fingerprint&&x.calls==y.calls&&x.e0==y.e0&&x.e1==y.e1);
  assert(!memcmp(x.cursor,y.cursor,sizeof(x.cursor))&&!memcmp(x.credits,y.credits,sizeof(x.credits))&&!memcmp(x.masks,y.masks,sizeof(x.masks)));
  assert(x.cap==y.cap&&x.rcs==y.rcs&&x.all==y.all&&x.dual==y.dual&&!memcmp(&x.n,&y.n,sizeof(x.n)));
  probes+=y.n.emptyProbes;
 }
 printf("PASS RCS 60000 pairs including cursor changes after no-fill, empty_probes=%llu\n",probes);
}
static volatile uint64_t sink;
template<bool alt>static double bench(int n,int active,bool sparse){
 Model m{};m.fill=1;m.credits[0]=m.cap=16;int last=0;
 for(int j=0;j<n;j++){last=sparse?(j*19+7)%64:j;m.masks[0]|=1ULL<<last;}
 for(int j=0;j<64;j++){m.ch[j]=buffers[j].v;set(j,active && j==last,0);}
 const int count=24576;
 auto start=clock_gettime_nsec_np(CLOCK_THREAD_CPUTIME_ID);
 for(int i=0;i<count;i++){
   m.e0=nullptr;m.calls=0;m.cursor[0]=(i*13)&63;
   test<alt>(m);
 }
 auto end=clock_gettime_nsec_np(CLOCK_THREAD_CPUTIME_ID);
 sink=m.n.emptyProbes+m.fingerprint+m.calls+m.rcs;
 assert(end>start);return double(end-start)/count;
}

int main(){
 verify();
 puts("sparse,bound,one_ready,block,order,ns_per_call");
 std::mt19937_64 gen(39002);
 for(int j=0;j<16;j++){
   int seq[28];for(int i=0;i<28;i++)seq[i]=i;
   std::shuffle(seq,seq+28,gen);
   for(int sel:seq){
     int nums[]={1,2,4,8,16,24,32};
     int n=nums[sel%7],active=(sel/7)%2,sparse=sel/14;
     for(int k=0;k<4;k++){
       bool b=((j+sel)%2)^(k==1||k==2);
       double ns=b?bench<true>(n,active,sparse):bench<false>(n,active,sparse);
       printf("%d,%d,%d,%d,%c,%.5f\n",sparse,n,active,j,b?'B':'A',ns);
     }
   }
 }
}
