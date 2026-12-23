#include <cstdio>
#include <cassert>
#include <cstring>
#include <stdint.h>
#include "ASUSBcsVisibility.hpp"
#include "ASUSCsbSemWaitFix.hpp"
using namespace ASUSBcsVisibility;
alignas(4096) uint8_t page[4096],acc[8192],cs[8192],ctx[256],el[32],desc[64],buf[128],img[8192],channel[128],task[1024],stamp[128],base[8192];
template<class T>void put(uint8_t*p,T v){memcpy(p,&v,sizeof(v));}
uint32_t ticks,slow,change,slot,rawType,rawId,finalType,delivered,decoded;
uint32_t gCsbInvalidBankN,gCsbSkipN,gCsbResyncN,gXeCsbHeadFix=1;
uint64_t gRecPostTicket;
bool gAsusBcsCsbFrozen;
ASUSCsbSemWaitFix::State gXeCsbSemFixState{};
bool inject;
bool xeKptr(uintptr_t p){
 if(inject && p==(uintptr_t)ctx){put(page+0x44+slot*8,6u<<15);inject=false;}
 return p!=0;
}
struct P{unsigned engine,last,enter,complete;};
P q3Begin(...){return {};}
struct Stub{void extend(...){} void finish(...){} } q3,q4;
unsigned long long mach_absolute_time(){return 0;}
void q4Fault(unsigned,unsigned){}
bool checkKernelArgument(const char*){return false;}
void xeEv(...){}
void asusWakeSourceEvent(...){}
void asusBcsCsbEvent(...){}
void asusBcsEvent(...){}
void xeGtRecordA2I(...){}
void xeRecNoteRcsCsbComplete(...){}
void resync(void*,const uint32_t*){put(cs+0x50,1u);}
auto gOrgCsbI2A=&resync;
void IODelay(unsigned n){
 if(n==2){slow+=2;return;}
 assert(n==1);
 if(++ticks==change){put(page+0x40+8*slot,Complete);put(page+0x44+8*slot,0x60000u);}
}
uint64_t gOrgCsbDetail(void*,uint32_t*out,uint32_t*idx){
 assert(*idx==slot);++decoded;
 out[0]=rawType;out[1]=rawId;
 return 7;
}
void gOrgCsbA2I(void*,const uint32_t *e){put(base+33*64,101u);++delivered;finalType=e[0];}
#define FunctionCast(x,y) y
#include "mock.hpp"
#include "dispatch.inc"
void one(unsigned prev,unsigned start,unsigned sh,unsigned i,unsigned lo,unsigned hi,unsigned bank,unsigned id,unsigned type,unsigned flags,int mode){
 AsusB6::enabled=1;AsusB6::pending=0;
 memset(AsusB6::keys,0,sizeof(AsusB6::keys));
 AsusB6::buffer={0x36435342,1,88,0,{}};
 put(base+33*64,100u);
 stats={};gXeCsbSemFixState={};gAsusBcsCsbFrozen=false;
 ticks=slow=delivered=decoded=finalType=gCsbSkipN=gCsbResyncN=0;
 rawType=type;rawId=flags;inject=mode && id==6;slot=i;change=mode?8:9;
 memset(cs,0,sizeof(cs));put(cs+0x10,acc);put(cs+0x28,desc);desc[0]=2;
 put(cs+0x68,page);put(cs+0x50,bank);put(cs+0x30+16*bank,el);put(el,ctx);put(ctx+0x7c,id);
 put(page+0xbc,i);put(page+0x40+prev*8,start);put(page+0x44+prev*8,sh);
 put(page+0x40+i*8,lo);put(page+0x44+i*8,hi);
 put(ctx+0x98,buf);put(buf+0x20,uint64_t(sizeof(img)));put(buf+0x38,img);
 put(img+0x1010,0x22034u);put(img+0x1018,0x22030u);
 put(img+0x1014,mode==3?0x100u:0x200u);put(img+0x101c,0x200u);put(el+8,0x200u);
 put(ctx+0xb8,channel);put(channel+0x20,33u);put(acc+0x150,task);put(task+0x288,stamp);put(stamp+0x38,base);
 put(base+(64+33)*64,9u);put(base+(64+33)*64+4,uint16_t(8));put(base+8*64,8u);
 if(mode && mode!=4){rawType=24;rawId=0x60000000|(id<<5);}
 uint32_t out[2]={};assert(xeCsbDetail(cs,out,&i)==7 && decoded==1);
 if(mode==2)put(ctx+0x7c,hi>>15);
 if(mode==5){assert(bank==0);put(cs+0x30,(uint8_t*)nullptr);put(cs+0x40,el);}
 if(mode==6)put(cs+0x50,2u);
 xeCsbA2I(cs,out);
 if(stats.count){
  auto &b=AsusB6::buffer;auto &r=b.rows[0];
  assert(b.used==1 && r.seal==1 && !AsusB6::pending && r.sameOutput);
  assert(r.valid==3 && r.channel==33 && r.before==100 && r.after==100+delivered);
  assert(r.resynced==gCsbResyncN);
  assert(r.outcome==(!delivered?AsusB6::Refused:mode==3?AsusB6::PatchedWait:AsusB6::NativeReturned));
  if(id==6 && mode==1){auto *f=fopen("fixture.bin","wb");assert(f);assert(fwrite(&b,1,sizeof b,f)==sizeof b);fclose(f);}
 }else assert(!AsusB6::buffer.used);
 assert(out[0]==rawType && out[1]==rawId);
 if(!mode && id==(hi>>15)){assert(!stats.count && delivered==1 && finalType==type);return;}
 if(!mode)assert(stats.expired==1 && !delivered && gAsusBcsCsbFrozen);
 else {
  assert(stats.stable==1 && stats.confirmed==unsigned(mode!=4));
  if(id==6)assert(stats.first.polls==0 && stats.first.lastHi==(6u<<15) && stats.first.hi==(12u<<15));
  if(mode==1)assert(delivered==1 && finalType==24);
  if(mode==2||mode==4||mode==6)assert(!delivered);
  if(mode==3)assert(delivered==1 && finalType==0x888 && slow==10);
  if(mode==5)assert(delivered==1 && gCsbResyncN==1);
 }
 printf("mode=%d confirmed=%u delivered=%u type=%x resync=%u delay_request_us=%u\n",mode,stats.confirmed,delivered,finalType,gCsbResyncN,ticks+slow);
}
int main(){
 unsigned a,b,c,i,l,h,k,id,p,j,t,f,n=0,bad=0;
 while(scanf("%u%u%u%u%u%u%u%u%u%u%u%u",&a,&b,&c,&i,&l,&h,&k,&id,&p,&j,&t,&f)==12){
  ++n;assert(p==~0u && i==j);
  one(a,b,c,i,l,h,k,id,t,f,0);
  if(id!=(h>>15)){++bad;for(int m=1;m<=6;m++)one(a,b,c,i,l,h,k,id,t,f,m);}
 }
 assert(n==208 && bad==2);puts("historical PASS");
 for(unsigned k=0;k<2;k++)for(int m=0;m<=6;m++){
  if(k && m==5)continue;
  one(2,196633,67076096,3,67076120,393216,k,6,24,0x60000180,m);
 }
 puts("W2 PASS");
}
