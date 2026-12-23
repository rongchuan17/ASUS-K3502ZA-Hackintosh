// Test only. In-memory objects stand in for the accelerator and its streams.
#include <cstdint>
#include <cstring>
#include <cstdio>
#include <initializer_list>
#include <cassert>
#include "ASUSResetPendingReplay.hpp"
#include "ASUSCsbSemWaitFix.hpp"
static uint8_t acc[0x1260],sched[0xd00],cs[0x1c50],desc[8],item[16],ctx[0xe0],other[16],ctx2[0xe0];
static uint64_t addr(void *p){return reinterpret_cast<uint64_t>(p);}
template<typename T> static void put(uint8_t *p,size_t offset,T val){memcpy(p+offset,&val,sizeof(T));}
static int calls,seen,fail,change,bank,failBase,baseReads;
static unsigned eng;
static uint32_t tail=0x140,head=7;
static uint64_t progress=6547;
static int gRecPendFixOn=1;
static bool gAsusBcsNofaultCopy=true;
static uint32_t gRecPendReadFailSkips,gRecPendCompletedSkips,gRecPendUnstableSkips,gRecPendResubmits;
static uint32_t gRecCcsSampleFailures,gRecCcsExtraCalls,gRecCcsMotionSkips,gRecCcsItemSkips;
static void post(void *p,uint32_t flags){assert(p==cs && flags==0x80 && ctx[0xc9]==1);calls++;}
static auto gOrgCs5Submit=&post;
static void mutate(){
 if(change&1)put(cs,0x1c40,uint64_t(6548));
 if(change&2)put(cs,0x1c04,uint32_t(0));
 if(change&4)put(item,8,uint32_t(0x1c0));
 if(change&8)put(cs,0x38,addr(other));
 if(change&16)put(cs,0x48,addr(other));
 if(change&32)put(cs,0x50,uint32_t(1-bank));
 if(change&64)put(cs,0x1c3c,uint8_t(1));
 if(change&128)put(cs,0x30+16*(1-bank),uint64_t(0));
 if(change&256)put(cs,0x30+16*bank,addr(other));
 if(change&512)put(item,0,addr(ctx2));
 if(change&1024)put(cs,0x30+16*(1-bank),addr(other));
 if(change&2048)put(item,8,uint32_t((change&4?0x1c0:0x140)|0x80000001));
}
namespace ASUSUiTimeoutDiag {
template<typename T> static bool read(uint64_t ptr,uint64_t off,T& val){
 bool special=(ptr==addr(cs)&&(off==0x1c40||off==0x1c04)) || (ptr==addr(item)&&off==8);
 if(special){if(++seen==fail)return false;}
 else if(++baseReads==failBase)return false;
 auto ok=[&](void *q,size_t n){return ptr==addr(q)&&off+sizeof(T)<=n;};
 assert(ok(acc,sizeof acc)||ok(sched,sizeof sched)||ok(cs,sizeof cs)||ok(item,sizeof item)||ok(other,sizeof other)||ok(ctx,sizeof ctx)||ok(desc,sizeof desc));
 memcpy(&val,reinterpret_cast<void*>(ptr+off),sizeof(T));
 if(ptr==addr(ctx)&&off==0xc9)mutate();
 return true;
}
}
namespace Original {
#include "old.inc"
}
namespace Lab {
#include "new.inc"
}
struct Result {bool submitted;int reads;uint32_t sample,extra,motion,item,unstable;};
static Result run(bool alt,int invalid=0){
 calls=seen=baseReads=0;
 gRecPendReadFailSkips=gRecPendCompletedSkips=gRecPendUnstableSkips=gRecPendResubmits=0;
 gRecCcsSampleFailures=gRecCcsExtraCalls=gRecCcsMotionSkips=gRecCcsItemSkips=0;
 memset(cs+0x30,0,0x28);ctx[0xc9]=ctx2[0xc9]=0;desc[0]=invalid==5?6:eng;
 put(acc,0x1250,addr(sched));put(sched,0xca0+8*eng,addr(cs));put(cs,0x28,addr(desc));
 put(cs,0x50,uint32_t(invalid==1?2:bank));
 put(cs,0x1c04,head);put(cs,0x1c40,progress);put(cs,0x1c3c,uint8_t(invalid==2));
 if(invalid!=3)put(cs,0x30+16*(1-bank),addr(item));
 if(invalid==4)put(cs,0x30+16*bank,addr(item)); // historical both EL0 slots point to the same item
 put(item,0,invalid==6?uint64_t(0):addr(ctx));put(item,8,tail);put(other,0,addr(ctx));
 bool yes=alt?Lab::xeRecResubmitPendingIfDropped(acc,eng):Original::xeRecResubmitPendingIfDropped(acc,eng);
 assert(int(yes)==calls&&gRecPendResubmits==unsigned(calls)&&ctx[0xc9]==calls&&!ctx2[0xc9]);
 assert(gRecCcsExtraCalls==unsigned(alt&&eng==1&&yes));
 return {yes,seen,gRecCcsSampleFailures,gRecCcsExtraCalls,gRecCcsMotionSkips,gRecCcsItemSkips,gRecPendUnstableSkips};
}
int main(){
 int cases=0,added=0,orig=0,lab=0,others=0,changed=0,filtered=0,oldfail=0;
 for(eng=0;eng<6;eng++)for(bank=0;bank<2;bank++){
  fail=failBase=change=0;
  for(int i=1;i<=6;i++){assert(!run(false,i).submitted&&!run(true,i).submitted);oldfail++;}
  for(failBase=1;failBase<=13;failBase++){assert(!run(false).submitted&&!run(true).submitted);oldfail++;}
  failBase=0;
  for(fail=0;fail<=6;fail++)for(change=0;change<4096;change++){
   auto x=run(false),y=run(true);cases++;
   // The original requires stable bank, flag, selected item, active EL0 and context.
   const bool stable=(change&0x7e0)==0;
   assert(x.submitted==stable);
   assert(y.submitted==(stable&&(eng!=1||(!fail&&!(change&31)))));
   assert(x.reads==0);
   if(eng!=1){assert(!y.reads&&!y.sample&&!y.item&&!y.motion);others++;}
   if(eng==1&&stable){
    orig+=x.submitted;lab+=y.submitted;
    if(fail){assert(y.sample==1&&!y.item&&!y.motion);filtered++;}
    else if(change&31){
     assert(y.unstable==1&&y.item==bool(change&28)&&y.motion==bool(change&3));changed++;
    }else assert(y.reads==6&&y.extra);
   }
   added+=y.submitted&&!x.submitted;
  }
 }
 printf("PASS matrix=%d nonCCS=%d invalid_or_prior_read_fail=%d additional_submits=%d CCS_old_calls=%d CCS_new_calls=%d changed=%d observation_failure=%d\n",cases,others,oldfail,added,orig,lab,changed,filtered);
 eng=1;bank=0;fail=failBase=0;
 for(int m:{0,1,2,4,8,16,2048}){
  change=m;auto x=run(false),y=run(true);printf("mutation=%d old=%d new=%d item=%u motion=%u\n",m,x.submitted,y.submitted,y.item,y.motion);
 }
 change=0;
 unsigned clean=0;
 for(bank=0;bank<2;bank++)for(head=0;head<8;head++)for(unsigned j=0;j<4096;j++){
  tail=(j*516u)&ASUSCsbSemWaitFix::kRingOffsetMask;
  progress=j%2?UINT64_MAX-j:j;
  auto x=run(false),y=run(true);
  assert(x.submitted && y.submitted && x.reads==0 && y.reads==6 && !y.sample && !y.unstable);
  clean++;
 }
 printf("stable pairs %u original=candidate, one supplemental call each\n",clean);
 bank=0;progress=6547;head=7;tail=0x140;
 change=0;assert(!run(false,4).submitted&&!run(true,4).submitted);printf("historical identical EL0 pair: neither wrapper adds an extra submit\n");
}
