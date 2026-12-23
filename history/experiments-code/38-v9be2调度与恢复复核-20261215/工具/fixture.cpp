#include <cassert>
#include <cstdint>
#include <cstdio>
#include <thread>
#include <atomic>
#include <vector>
#include "ASUSRcsResetWa.hpp"
#include "ASUSCsbSemWaitFix.hpp"
namespace ASUSGpuResetDiag {
uint64_t clockNs=100000;
uint64_t nowNs(){return clockNs;}
}
static bool gAsusBcsCsbFrozen;
static bool invalid;
static bool xeCsbEventoInvalido(void*,const uint32_t*,bool,uint32_t,bool){return invalid;}
static bool xeCsbResync(void*,const uint32_t*){return false;}
static void IODelay(uint32_t){}
static bool xeKptr(uint64_t x){return x!=0;}
static void xeEv(uint32_t,uint32_t,uint32_t,uint32_t){}
static void asusWakeSourceEvent(uint32_t,uint32_t,uint32_t,uint32_t,uint32_t){}
static void mock(void*,const uint32_t*);
#define FunctionCast(x,y) mock
#include "selected.inc"
struct Image {
 alignas(16) uint8_t acc[0x1200], cs[0x80], desc[8],item[16],ctx[0xc0],chan[48],task[0x290],buf[0x40],stampBuf[0x40],stamps[8192],img[0x1400];
 template<typename T> static void put(uint8_t *b,unsigned off,T val){*reinterpret_cast<T*>(b+off)=val;}
 void init(unsigned eng,bool waiting){
   desc[0]=eng;put(cs,0x10,acc);put(cs,0x28,desc);put(cs,0x30,item);put(item,0,ctx);
   put(acc,0x1190,0x80u);put(ctx,0x98,buf);put(buf,0x20,uint64_t(sizeof img));put(buf,0x38,img);
   uint32_t base=ASUSCsbSemWaitFix::engineBaseForType(eng);
   put(img,0x1010,base+0x34u);put(img,0x1018,base+0x30u);
   put(img,0x1014,64u);put(img,0x101c,waiting?128u:64u);put(item,8,128u);
   put(ctx,0xb8,chan);put(chan,0x20,7u);put(acc,0x150,task);
   put(task,0x288,stampBuf);put(stampBuf,0x38,stamps);
   put(stamps,71*64,10u);put(stamps,71*64+4,uint16_t(3));
 }
};
static Image buf{};
static void arm(bool special,bool success=true){
 const uint64_t start=ASUSGpuResetDiag::nowNs()-1000;
#ifdef NEW
 auto serial=xeRecStartObservation();xeRecArmObservation(serial,success,special,start);
#else
 if(!success)return;
 ASUSRcsResetWa::armPostResetAwait(gDiag801,special,start);
 gRecPostResetDoneNs=start;gRecPostResetAwaitKind=special?2:1;
#endif
}
static uint32_t pending(){
#ifdef NEW
 return xeRecCurrentKind();
#else
 return gRecPostResetAwaitKind;
#endif
}
static unsigned calls,detected,seen;
static uint32_t action;
static uint64_t digest=0;
static void mock(void*cs,const uint32_t*ev){
 assert(cs==buf.cs);calls++;seen=ev?ev[0]:0;detected=ev?ev[1]:0;
 digest=(digest*1099511628211ULL)^seen^((uint64_t)detected<<32);
 if(action==1)arm(false);
 if(action==2)arm(true);
 if(action==3)arm(false,false);
}
static unsigned deliver(uint32_t type,unsigned eng,bool patch,bool excluded,unsigned switchTo){
 buf.init(eng,patch);invalid=excluded;action=switchTo;
 uint32_t event[2]={type,0x100};uint32_t was=gRecRcsPostCbOk;
 unsigned old=calls;
 xeCsbA2I(buf.cs,event);
 assert(calls-old==!excluded);
 if(!excluded)assert(detected==event[1] && seen==(patch?0x888u:type));
 return gRecRcsPostCbOk-was;
}
static void examples(){
 arm(false);unsigned nativeWait=deliver(0x888,0,false,false,0);
 arm(true);unsigned patchedWait=deliver(0x18,0,true,false,0);
 arm(false);unsigned replaced=deliver(0x18,0,false,false,2);
 unsigned next=deliver(0x18,0,false,false,0);
 arm(true);unsigned failed=deliver(0x18,0,false,false,3);
 printf("native_wait=%u patched_wait=%u switched=%u next=%u failed=%u\n",nativeWait,patchedWait,replaced,next,failed);
#ifdef NEW
 assert(!nativeWait&&!patchedWait&&!replaced&&next==1&&!failed);
#else
 assert(nativeWait&&patchedWait&&replaced&&!next&&failed);
#endif
}
int main(){
 examples();
 unsigned n=0,count=0;
 for(unsigned k=0;k<2;k++)for(unsigned eng=0;eng<6;eng++)
 for(unsigned type=0;type<4096;type++)for(unsigned sw=0;sw<4;sw++){
  arm(k);unsigned ok=deliver(type,eng,false,false,sw);count+=ok;n++;
#ifdef NEW
  assert(ok==(eng==0&&sw==0&&type==0x18));
  unsigned target=sw==3?0:sw?sw:(ok?0:k+1);
  assert(pending()==target&&gDiag801.postResetAwaitKind==target);
#else
  assert(ok==(eng==0));
#endif
 }
 for(unsigned eng=0;eng<6;eng++){
  arm(false);assert(!deliver(0x18,eng,false,true,0));assert(pending()==1);
 }
 printf("cases=%u counted=%u calls=%u digest=%llu\n",n,count,calls,(unsigned long long)digest);
#ifdef NEW
 assert(count==2 && gRecPostPatched==1);
 arm(false);ASUSGpuResetDiag::clockNs+=UINT64_C(5000000000000);
 assert(deliver(0x18,0,false,false,0)==1);
 assert(gRec801PostCbLatencyUs==UINT32_MAX&&gDiag801.lastPostCbLatencyUs==5000000001ULL);
 arm(true);assert(gRec801PostCbLatencyUs==0&&gDiag801.lastPostCbCompleted==0);
 uint64_t t=gRecPostTicket;
 assert(xeRecTryPostWriter());xeRecNoteRcsCsbComplete(buf.cs,t,0x18,false);xeRecEndPostWriter();
 assert(gRecPostDropped==1&&pending()==2);
 uint32_t before=gRecRcsPostCbOk,sp=gRec801PostCbOk;
 for(unsigned r=0;r<48;r++){
   arm(true);const uint64_t token=gRecPostTicket;
   std::vector<std::thread> workers;
   std::atomic<bool> go{false};
   for(unsigned i=0;i<8;i++)workers.emplace_back([&]{
     while(!go.load(std::memory_order_acquire))std::this_thread::yield();
     xeRecNoteRcsCsbComplete(buf.cs,token,0x18,false);
   });
   go.store(true,std::memory_order_release);for(auto &w:workers)w.join();
   assert(!pending()&&gDiag801.lastPostCbCompleted&&gDiag801.postResetAwaitKind==0);
 }
 assert(gRecRcsPostCbOk==before+48&&gRec801PostCbOk==sp+48);
 auto x=xeRecStartObservation();auto y=xeRecStartObservation();
 xeRecArmObservation(y,true,true,100);xeRecArmObservation(x,true,false,200);
 assert(pending()==2&&gDiag801.lastResetDoneNs==100);
 puts("writer_busy=skip latency=saturated concurrent=48x8 accepted=48 stale_arm=rejected");
#endif
}
