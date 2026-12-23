#define V3 1
#include <cstdio>
#include <cassert>
#include <cstring>
#include <vector>
#include "ASUSResetPendingReplay.hpp"
#include "ASUSStrandedChannelDiag.hpp"
#include "ASUSCsbSemWaitFix.hpp"
static void replay(){
 using namespace ASUSResetPendingReplay;
 State post{0,0,{0,0,10,0},10,20};
 unsigned observed=0;
 for (unsigned i=0;i<6;i++){
   uint64_t slots[]={0,0,10,0};
   if(i==1)slots[2]=0;
   if(i==2)slots[2]=11;
   if(i==3)slots[0]=15;
   auto pre=capturePreReset(0,0,slots);
#ifdef V3
   pre.pendingCtx=20;
#endif
   State a=post,b=post;
   if(i==4)b.slots[1]=99;
   if(i==5)b.pendingCtx=21;
   bool allowed=shouldResubmitGuarded(pre,a,b);
   if(allowed)observed|=1u<<i;
 }
 printf("replay same,empty,replaced,active,EL1 change,ctx change -> mask %x\n",observed);
#ifdef V3
 assert(observed==1);
#else
 assert(observed==31);
#endif
}
static void wake(){
 using namespace ASUSStrandedChannelDiag;
 State s{};
 Observation o{7276483643817ULL,32,2,835143,835142,1,1,1,0,1,1,8,1078722,1078721,0,465,465,0,15};
 assert(!decideWakeKind(o,s));o.chanTail++;
 auto waits=decideWakeKind(o,s);o.valid=9;
 auto unknown=decideWakeKind(o,s);o.valid=15;o.waitSatisfied=1;o.waitTargetReturned++;
 assert(decideWakeKind(o,s)==1);o.inWaitQueue=0;
 assert(decideWakeKind(o,s)==2);
 recordAndMaybeWake(s,o,1,[](uint64_t,uint32_t){return false;});
 printf("missing callback recorded wake=%u\n",o.wakeTriggered);
#ifdef V3
 assert(!o.wakeTriggered);
#else
 assert(o.wakeTriggered==2);
#endif
 printf("actual 32->8 empty ring=0; pending work with unmet wait=%u, unreadable=%u\n",waits,unknown);
#ifdef V3
 assert(!waits&&!unknown);
#else
 assert(waits==2&&unknown==2);
#endif
}
static void sem(){
    using namespace ASUSCsbSemWaitFix;
    // Build synthetic kernel structures matching offsets in ASUSCsbSemWaitFix.hpp
    std::vector<uint8_t> cs(0x2000, 0), acc(0x2000, 0), desc(0x40, 0), el0(0x40, 0);
    std::vector<uint8_t> ctx(0x200, 0), buf(0x100, 0), img(0x2000, 0);
    std::vector<uint8_t> channel(0x40, 0), ktask(0x400, 0), stampBuf(0x100, 0);
    std::vector<uint8_t> stampBase(0x100 * 64u, 0);

    auto writePtr = [](std::vector<uint8_t> &v, size_t off, const void *p) {
        uint64_t u = reinterpret_cast<uint64_t>(p);
        std::memcpy(&v[off], &u, sizeof(u));
    };

    desc[0] = 1u; // CCS0 engine
    writePtr(cs, 0x10u, acc.data());
    writePtr(cs, 0x28u, desc.data());
    *reinterpret_cast<uint32_t *>(&cs[0x50u]) = 0u;
    writePtr(cs, 0x30u, el0.data());
    writePtr(el0, 0x0u, ctx.data());
    *reinterpret_cast<uint32_t *>(&el0[0x08u]) = 0x200u; // el0Tail fixed at 0x200
    *reinterpret_cast<uint32_t *>(&ctx[0x7cu]) = 42u;
    writePtr(ctx, 0x98u, buf.data());
    writePtr(ctx, 0xb8u, channel.data());
    *reinterpret_cast<uint32_t *>(&channel[0x20u]) = 28u;
    writePtr(acc, 0x150u, ktask.data());
    writePtr(ktask, 0x288u, stampBuf.data());
    writePtr(stampBuf, 0x38u, stampBase.data());

    *reinterpret_cast<uint64_t *>(&buf[0x20u]) = 0x2000u;
    writePtr(buf, 0x38u, img.data());
    *reinterpret_cast<uint32_t *>(&img[0x1010u]) = 0x1a034u; // CCS HEAD reg
    *reinterpret_cast<uint32_t *>(&img[0x1018u]) = 0x1a030u; // CCS TAIL reg
    *reinterpret_cast<uint32_t *>(&img[0x1014u]) = 0x100u;   // stuck HEAD

    // Wait slot for ch 28 wants ch 32 stamp 10; ch 32 already at stamp 20 (alreadySignaled)
    *reinterpret_cast<uint32_t *>(&stampBase[(0x40u + 28u) * 64u]) = 10u;
    *reinterpret_cast<uint16_t *>(&stampBase[(0x40u + 28u) * 64u + 4u]) = 32u;
    *reinterpret_cast<uint32_t *>(&stampBase[32u * 64u]) = 20u;

    State state{};
    uint32_t e[2] = {0x03ff8018u, 0x00030000u}; // A2I without bit 7
    uint32_t patched[2] = {};
    auto isKptr = [](uint64_t p) { return p != 0u; };
    auto set32=[](auto &v,unsigned off,uint32_t n){memcpy(v.data()+off,&n,4);};
    set32(img,0x101c,0x200);
    auto ctx2=ctx,channel2=channel,img2=img,buf2=buf,el2=el0;
    writePtr(ctx2,0x98,buf2.data());writePtr(ctx2,0xb8,channel2.data());
    writePtr(buf2,0x38,img2.data());writePtr(el2,0,ctx2.data());
    set32(ctx2,0x7c,43);set32(channel2,0x20,29);
    for(unsigned rounds : {24u,240u}){
      for(int mode=0;mode<=6;mode++){
        unsigned count=0,us=0; State isolated[2]{};
        state={};
        for(unsigned i=0;i<rounds;i++){
          unsigned index=(mode==1||mode>=5)?28+i%2:28;
          unsigned id=index==28?42:43;
          uint32_t slot=(64+index)*64;
          writePtr(cs,0x30,index==28?el0.data():el2.data());
          set32(stampBase,slot,mode==2?10+i%2:mode==3&&i%2?21:10);set32(stampBase,slot+4,32);
          set32(stampBase,32*64,20);
          set32(img,0x1014,0x100);
          set32(img,0x101c,0x200);
          e[0]=0x18;e[1]=id<<5;
          auto &active=mode>=5?isolated[index-28]:state;
          if(mode==6 && i==rounds/2)set32(img,0x1014,0x200);
          auto act=inspectAndPatchActiveToIdle(cs.data(),e,patched,active,isKptr,[&](uint32_t t){
           us+=t;
           if(mode==4){set32(img,0x101c,0x180);set32(img,0x1014,0x180);}
          });
          if(act==Action::PatchWaitOnSemaphore)count++;
        }
        printf("CCS mode=%d n=%u -> patched=%u abort=%u requested_us=%u\n",mode,rounds,count,state.stats.abortCount+isolated[0].stats.abortCount+isolated[1].stats.abortCount,us);
        if(mode==0||mode==4)assert(count==4);
        if(mode==1)assert(count==8);
        if(mode==5)assert(count==8);
        if(mode==6)assert(count==12);
        if(mode==2)assert(count==12);
        if(mode==3)assert(count==12+rounds/2);
      }
    }
}
int main(){replay();wake();sem();}
