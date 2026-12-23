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
 id devs[9];for(int i=0;i<9;i++)devs[i]=[Dev new];
 for(int j=0;j<3;j++){
  int width=(int[]){16,32,64}[j];
  batch(devs[0],0,width);
  int a=atomic_load(&allocs);
  for(int i=0;i<96;i++)batch(devs[0],0,width);
  printf("%d %d\n",width,atomic_load(&allocs)-a);
  assert(atomic_load(&allocs)-a==96*MAX(0,width-(int)XE_TMP_T0_CAP));
 }
 id *list=devs;
 dispatch_apply(8,dispatch_get_global_queue(QOS_CLASS_UTILITY,0),^(size_t j){
  for(int i=0;i<2500;i++)batch(list[(i/17+j)%9],(i+j)%3,1+i%5);
 });
 assert(!g_stat_tmp_inflight_bytes);
 for(int i=0;i<8;i++){
  XeDevBlitCache *c=&g_dev_caches[i];
  assert(c->poolT0N<=XE_TMP_T0_CAP&&c->poolT1N<=3&&c->poolT2N<=3);
  while(c->poolT0N)[c->poolT0[--c->poolT0N] release];
  while(c->poolT1N)[c->poolT1[--c->poolT1N] release];
  while(c->poolT2N)[c->poolT2[--c->poolT2N] release];
 }
 assert(atomic_load(&allocs)==atomic_load(&frees));
 for(int i=0;i<9;i++)[devs[i] release];
 puts("PASS");
}}
