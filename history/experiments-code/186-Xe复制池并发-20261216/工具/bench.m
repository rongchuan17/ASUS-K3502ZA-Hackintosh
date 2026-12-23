#import "common.h"
#include <stdatomic.h>
static atomic_int allocs,frees;
@interface Slot:NSObject { @public atomic_int held; id owner; NSUInteger size; }
@end
@implementation Slot
-(void)dealloc {assert(!atomic_load(&held));atomic_fetch_add(&frees,1);[super dealloc];}
@end
@interface Dev:NSObject
@end
@implementation Dev
-(id)newBufferWithLength:(NSUInteger)n options:(NSUInteger)o {
 assert(o==MTLResourceStorageModePrivate);
 Slot *b=[Slot new];b->owner=self;b->size=n;atomic_fetch_add(&allocs,1);return b;
}
@end
static void batch(id dev,int tier,int count){
 id slots[64];NSUInteger sz=0;
 for(int i=0;i<count;i++){
  Slot *s=(Slot*)xe_tmp_get(dev,tier,&sz);
  assert(s&&s->size==sz&&s->owner==dev&&!atomic_exchange(&s->held,1));slots[i]=s;
 }
 for(int i=count-1;i>=0;i--){
  Slot *s=slots[i];assert(atomic_exchange(&s->held,0));
  xe_tmp_put(dev,tier,sz,(id)s);
 }
}
int main(){@autoreleasepool{
 id dev=[Dev new];for(int t=0;t<3;t++)batch(dev,t,3);
 for(int i=0;i<7;i++)for(int mode=0;mode<3;mode++){
  int workers=mode?3:1;
  uint64_t t=clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
  dispatch_apply(workers,dispatch_get_global_queue(QOS_CLASS_UTILITY,0),^(size_t j){
    for(int r=0;r<10000;r++)batch(dev,mode==2?j:0,1);
  });
  uint64_t dur=clock_gettime_nsec_np(CLOCK_UPTIME_RAW)-t;
  assert(atomic_load(&allocs)==9&&!g_stat_tmp_inflight_bytes);
  printf("%d %d %.2f\n",i,mode,dur/(10000.0*workers));
 }
}}
