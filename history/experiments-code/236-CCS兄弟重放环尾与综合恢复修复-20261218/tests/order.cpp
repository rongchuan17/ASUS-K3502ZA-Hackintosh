#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>
#include "ASUSRcsResetWa.hpp"
#include "ASUSResetPendingReplay.hpp"
#include "ASUSCcsRestoreCheck.hpp"
#if !defined(OLD) || !OLD
#include "ASUSCcsSiblingTailFix.hpp"
#endif
using mach_vm_address_t=uint64_t;
static bool gAsusBcsNofaultCopy=true;
static uint32_t epoch=1,armCount=0,extra=0;
static uint64_t now=10000000;
static uint64_t mach_absolute_time(){return now;}
static void absolutetime_to_nanoseconds(uint64_t x,uint64_t *p){*p=x;}
static void *threadId=(void*)1;
static void *current_thread(){return threadId;}
static void IODelay(uint32_t){}
struct IORegistryEntry {static IORegistryEntry *getRegistryRoot(){return nullptr;} bool setProperty(const char *,void*){return true;}};
struct OSData {static OSData *withBytesNoCopy(void*,size_t){return nullptr;}void release(){}};
struct IOService {void setProperty(const char*,uint32_t,unsigned){}};
#define IOLog(...) ((void)0)
#define xeEv(...) ((void)0)
#define FunctionCast(f,p) reinterpret_cast<decltype(&f)>(p)
namespace ASUSUiTimeoutDiag {
template<class T>static bool read(uint64_t p,uint64_t off,T &v){
 if (!p)return false;
 memcpy(&v,(void*)(p+off),sizeof(v));return true;
}
static void invalidateRecovery(){}
static void armRecovery(uint64_t){armCount++;}
static void armSiblingResume(uint64_t,uint32_t){}
}
namespace ASUSWakeEpochTrace{static uint32_t currentEpochValue(){return epoch;}}
#include "ASUSGpuResetDiag.hpp"
static uint64_t gRecPostTicket,gRecList[2],gRecGetDef,gRecSfw,gRecS5Proc,gOrgS5Proc;
static uint32_t gRecGood[2][64],gRecResets,gRecSibRestores,gRecSibReplays,gRecOwnFix,gRecSkipKick,gRecLast,gRecExFix,gRecExLastRcu;
static bool gRecGoodOk[2];
static uint32_t gDiag801Published=1;
static ASUSRcsResetWa::Diag801Record gDiag801{};
static void *volatile gRecPendAcc;
static volatile uint8_t *volatile gRecPendMmio;
static const uint32_t kXeRecEx[]={0x14800};
static std::string seq;
static uint32_t reg[0x20000/4],rcsWrites,ccsWrites,first,second;
static int scenario;
static uint32_t xeRecRd(volatile uint8_t*,uint32_t a){assert(a<sizeof(reg));return reg[a/4];}
static void xeRecWr(volatile uint8_t*,uint32_t a,uint32_t v){
 assert(a<sizeof(reg));
 if(a==0x2080){++rcsWrites;seq+='L';if(scenario==13&&rcsWrites==1)return;}
 if(a==0x1a080){++ccsWrites;seq+='l';}
 reg[a/4]=v;
}
static void xeFwGraceFlush(void*){}
static uint32_t xeRecCcsOn(void*){return 1;}
static void xeRecExSnapshot(void*,volatile uint8_t*){}
static uint32_t xeRecExFix(void*,volatile uint8_t*){seq+='W';return 256;}
static uint32_t xeRecReapplyAdlpRenderWa(void*,volatile uint8_t*){seq+='w';return 1;}
static bool xeRecResubmitPendingIfDropped(void*,uint32_t,const ASUSResetPendingReplay::PreResetState &s){
 if(ASUSResetPendingReplay::shouldAllowPostResetResubmit(s,s.currentBank))++extra;
 return false;
}
static bool asusBcsOriginalReset(void*,void*);
/*DRIVER*/
alignas(8) static uint8_t ring[0x900],acc[0x1400],sched[0xd00],cs[2][0x1d00],vt[0x200],eng[0xb0],desc[2]={0,1},tables[2][32*36],vec[2][24];
static ASUSGpuResetDiag::Record rec;
static int fw=0;
static void sfw(void*,bool get,uint32_t mask){assert(mask==7);fw+=get?1:-1;}
static uint32_t def(void*,uint32_t){return 0;}
template<class V> void put(uint8_t *p,unsigned off,V v){memcpy(p+off,&v,sizeof(v));}
static void (*change)(unsigned);
static void native(void*,uint32_t type,void*){
 assert(fw==1);
 seq+=type?'C':'R';
 if(type==1)first++;else second++;
 const auto &s=type?rec.ownAfterOrig:rec.sibAfterReplay;
 put(cs[type],0x50,s.currentBank);put(cs[type],0x1c3c,uint8_t(s.flag1c3c));
 put(cs[type],0x1c04,s.csbHead);
 if(change)change(type);
}
static bool asusBcsOriginalReset(void *,void*ctx){
 auto own=ring[0x40];
 if (scenario==4)return true;
 if (scenario==10)return false;
 if (scenario!=3)reg[(own?0x2080:0x1a080)/4]=0;
 if (scenario==5)cs[0][0x1c00]=0;
 if (scenario==6)sched[0xa88]=0;
 if (scenario==7)cs[1][0x30]^=1;
 if (scenario==8)reg[0x941c/4]=2;
 if (scenario==9)threadId=(void*)2;
 if (scenario==12)reg[0x1a080/4]=0;
 xeRecProc(sched,own,scenario==11?nullptr:ctx);
 threadId=(void*)1;
 if (scenario==14)reg[0x2080/4]=0x50000000;
 return true;
}
static void init(int test){
 scenario=test;
 seq.clear();extra=first=second=armCount=ccsWrites=rcsWrites=0;
 gRecOn=gRecExOn=gRecWaReapplyOn=1;
 ASUSGpuResetDiag::buffer={};
 gRecSfw=(uint64_t)sfw;gRecS5Proc=(uint64_t)xeRecProc;gOrgS5Proc=(uint64_t)native;gRecGetDef=(uint64_t)def;
 for(unsigned i=0;i<2;i++){
  gRecList[i]=(uint64_t)vec[i];put(vec[i],0,uint64_t(i?4:32));put(vec[i],16,(uint64_t)tables[i]);
  put(sched,0xca0+8*i,(uint64_t)cs[i]);put(cs[i],0x28,(uint64_t)(desc+i));
  auto &sn=i?rec.ownBefore:rec.sibBefore;
  put(cs[i],0x50,sn.currentBank);memcpy(cs[i]+0x30,sn.slots,32);
  put(cs[i],0x1c04,sn.csbHead);put(cs[i],0x1c40,sn.progress);
  cs[i][0x1c3c]=sn.flag1c3c;cs[i][0x1c00]=1;
 }
 sched[0xa88]=1;put(sched,0,(uint64_t)vt);put(vt,0x190,gRecS5Proc);put(sched,0x10,(uint64_t)acc);
 put(acc,0x1250,(uint64_t)sched);put(acc,0x1240,(uint64_t)reg);
 put(ring,0x10,(uint64_t)acc);put(ring,0x50,(uint64_t)reg);put(ring,0x70,2u);
 ring[0x40]=(test==2)?0:1;put(ring,0x78,gRecList[ring[0x40]]);
 put(ring,0x8b8+8*ring[0x40],(uint64_t)eng);put(eng,0xa4,test==4?4u:0u);
 memset(reg,0,sizeof(reg));reg[0x2080/4]=rec.snapHws;reg[0x1a080/4]=0x40005000;reg[0x229c/4]=0x8000;reg[0x14800/4]=1;
 if(test==1)gRecWaReapplyOn=0;
 if(test==15)reg[0x209c/4]=0x100;
 if(test==16)reg[0x229c/4]=0;
 if(test==17)put(vec[0],0,uint64_t(31));
}
#include "wrapper.inc"
int main(){
 FILE *in=fopen("tmp/fixture","rb");assert(in);
 assert(fread(&rec,384,1,in)==1&&rec.begin==1&&rec.end==1&&rec.own==1&&rec.sib==0&&rec.flags==45);
 assert(fread(tables[0],32*36,1,in)==1&&fread(tables[1],4*36,1,in)==1);fclose(in);
 assert(rec.snapHws==0x40004000&&rec.sibHws==0);
 assert(xeRecRcsLayout(tables[0],32));
 for(int i=0;i<32;i++)for(int k:{0,8}){
  tables[0][36*i+k]^=1;assert(!xeRecRcsLayout(tables[0],32));tables[0][36*i+k]^=1;
 }
 for(int i=0;i<=17;i++){
  init(i);bool ok=xeRecResetGraphicsEngine(ring,cs[1]);assert(ok==(i!=10));
  auto &r=ASUSGpuResetDiag::buffer.records[0];
  printf("case %d events=%s stage=%u\n",i,seq.c_str(),r.pad);fflush(stdout);
  assert(!gCcsOrderGate.owner&&!fw&&!extra);
  if(i==4||i==10){assert(!first&&!second&&!rcsWrites&&!ccsWrites);continue;}
  if(i==3){assert(first==1&&!second&&!rcsWrites&&r.pad==3);continue;}
  if(i==14){assert(first==1&&!second&&rcsWrites==1&&r.pad==7);continue;}
  assert(first==1&&second==1);
  if(i==2){assert(!rcsWrites&&ccsWrites==1&&armCount==1&&r.pad==0);continue;}
  assert(!armCount);
  if(i==0){assert(seq=="LWCR"&&rcsWrites==1&&r.pad==5&&r.flags==rec.flags&&r.did==rec.did);}
  else if(i==13){assert(rcsWrites==2&&r.pad==6);}
  else {assert(rcsWrites==1&&seq.find('C')<seq.find('L')&&seq.find('L')<seq.find('R'));}
 }
 init(0);xeRecResetGraphicsEngine(ring,cs[1]);auto ticket=gRecPostTicket;
 assert(xeRecCurrentKind()==3);
 xeRecNoteRcsCsbComplete(cs[1],ticket,0x18,false);
 xeRecNoteRcsCsbComplete(cs[0],ticket,0x18,true);
 xeRecNoteRcsCsbComplete(cs[0],ticket,0x80,false);
 assert(!gRecCcsRcsCb&&gRecPostTicket==ticket);
 now+=2400000;xeRecNoteRcsCsbComplete(cs[0],ticket,0x18,false);
 assert(gRecCcsRcsCb==1&&gRecCcsRcsUs==2400&&!gRecPostTicket);
 xeRecNoteRcsCsbComplete(cs[0],ticket,0x18,false);
 xeRecObserveSibling(xeRecStartObservation(),now,(uint64_t)cs[0]);
 epoch++;xeRecNoteRcsCsbComplete(cs[0],gRecPostTicket,0x18,false);
 assert(!gRecPostTicket&&gRecCcsRcsCb==1);
 traceOrigin();
 puts("PASS native table, captured 223825 state, extracted reset/route/post-CSB wrappers and failure paths");
}
