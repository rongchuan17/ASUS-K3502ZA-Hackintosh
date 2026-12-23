#include <cassert>
#include <cstdio>
#include <cstring>
#include "AsusQ9.hpp"
#include "AsusQ7.hpp"
#include "ASUSTaskLink.hpp"
alignas(8) static unsigned char ring[128],context[128];
static bool gAsusBcsReady;
static uint32_t gS5PushN,gRbLastStamp[64],gPerfRbSubmits[6],gPerfRbSubmitsTotal,gRbCount[64];
static AsusQ7::Trace<4096> q7Push;
static uint64_t clockval;
static uint64_t mach_absolute_time(){return ++clockval;}
namespace ASUSUiTimeoutDiag{static uint64_t now(){return ++clockval;}}
namespace ASUSWakeEpochTrace{static uint32_t currentEpochValue(){return 1;}}
static unsigned count[4],nb;
static void asusBcsSubmitEvent(unsigned k,unsigned id,unsigned a,unsigned b){
 assert(id==0x70 && a==5 && ((k==88 && b==7)||(k==89 && b==9)));++nb;
}
static void asusBcsRingEvent(unsigned,void*,unsigned=0){}
static void asusBcsBatchCapture(void*,unsigned,bool){}
static void xeEv(unsigned,unsigned,unsigned,unsigned){}
#define FunctionCast(func,ptr) ptr
static uint64_t gOrgS5Push(void *r,void *ctx,unsigned a,unsigned b,bool c,bool d){
 assert(r==ring&&ctx==context&&a==5&&b==7&&c&&!d);++count[0];return 0xfeed000000000009ull;
}
static uint64_t gOrgRbWriteStamp(void *r,unsigned stamp,bool flag){
 assert(r==ring&&flag&&stamp==0xffffffff);++count[1];return 7;
}
static uint64_t gOrgRbSemPoll(void *r,unsigned value,int peer){
 assert(r==ring&&value==0x80000000&&peer==27);++count[2];return 3;
}
static uint64_t xeS5Push(void*,void*,uint32_t,uint32_t,bool,bool);
static uint64_t gOrgRbSubmit(void *r){
 assert(r==ring);++count[3];assert(xeS5Push(r,context,5,7,true,false)==0xfeed000000000009ull);return 19;
}
#include "wrappers.hpp"
int main(){
 AsusQ9::init();ASUSTaskLink::enabled=true;
 for(int flags=0;flags<4;flags++)for(int eng=0;eng<7;eng++)for(int idx=-1;idx<=64;idx++){
   gAsusBcsReady=flags&1;AsusQ9::enabled=flags&2;
   memcpy(ring+0x38,&idx,4);ring[0x40]=context[0x6c]=eng;context[0x7c]=0x70;ring[0x64]=42;
   unsigned char backup[128];memcpy(backup,ring,128);
   auto &b=AsusQ9::buffer;unsigned n=b.issued,l=b.dropped,q7=q7Push.count,prior=nb;
   assert(xeRbSemPoll(ring,0x80000000,27)==3);
   assert(xeRbWriteStamp(ring,0xffffffff,true)==7);
   assert(xeRbSubmit(ring)==19);
   assert(memcmp(backup,ring,128)==0);
   assert(nb-prior==2u*(eng==2&&gAsusBcsReady));
   assert(q7Push.count-q7==unsigned(eng==0&&gAsusBcsReady));
   if(flags!=3||eng>2){assert(b.issued==n&&b.dropped==l);continue;}
   if(idx<0||idx>=64){assert(b.issued==n+1&&b.dropped==l+3);continue;}
   assert(b.issued==n+4&&b.dropped==l);
   auto *v=b.rows+n;
   assert(v[0].arg==27&&v[0].value==0x80000000&&v[1].value==0xffffffff);
   assert(v[2].arg==0x70&&v[3].value==42&&v[3].begin<v[2].begin);
   assert(v[2].begin+v[2].duration<v[3].begin+v[3].duration);
   const unsigned order[]={1,2,4,3};
   for(int i=0;i<4;i++)assert(v[i].meta==(order[i]|unsigned(eng<<8)|unsigned((i==2?255:idx)<<16)));
 }
 for(auto n:count)assert(n==1848);
 assert(gPerfRbSubmitsTotal==1848);
 printf("PASS 1848 hook groups, 7392 native calls, original arguments, results, BCS and Q7 recording\n");
}
