#import "common.h"
@interface Tmp:NSObject { @public id device; } @end
@implementation Tmp
-(id)device{return device;}
@end
@interface Dev:NSObject { @public BOOL fail; } @end
@implementation Dev
-(id)newBufferWithLength:(NSUInteger)n options:(NSUInteger)o{
 if(fail)return nil;
 assert(n==XE_TMP_T0_SZ);
 Tmp *b=[Tmp new];b->device=self;return b;
}
@end
@interface CB:NSObject { @public NSMutableArray *handlers;BOOL reject; } @end
@implementation CB
-(instancetype)init{if((self=[super init]))handlers=[NSMutableArray new];return self;}
-(void)addCompletedHandler:(void(^)(id))h{
 if(reject)@throw @"rejected";
 id b=[h copy];[handlers addObject:b];[b release];
}
-(void)finish{for(void (^b)(id) in handlers)b(self);[handlers removeAllObjects];}
-(void)dealloc{[handlers release];[super dealloc];}
@end
int main(){@autoreleasepool{
 Dev *d=[Dev new];CB *cb=[CB new];NSUInteger base;
 d->fail=YES;assert(!xe_pack_buffer((id)cb,(id)d,1,&base));d->fail=NO;
 cb->reject=YES;
 @try{xe_pack_buffer((id)cb,(id)d,128,&base);assert(0);}@catch(id e){assert([e isEqual:@"rejected"]);}
 cb->reject=NO;assert(!g_stat_tmp_inflight_bytes);
 assert(!xe_pack_buffer((id)cb,(id)d,0,&base));
 assert(!xe_pack_buffer((id)cb,(id)d,16385,&base));
 for(int j=1;j<=16384;j++){
  id old=nil;NSUInteger prev=0;
  for(int i=0;i<6;i++){
   id t=xe_pack_buffer((id)cb,(id)d,j,&base);assert(t);
   if(t==old)assert(base>=prev);else assert(!base);
   assert(!(base%64)&&base+63+j<=XE_TMP_T0_SZ);old=t;prev=base+63+j;
  }
  [cb finish];assert(!objc_getAssociatedObject(cb,&xe_pack_key)&&!g_stat_tmp_inflight_bytes);
 }
 [cb release];
 dispatch_apply(8,dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^(size_t lane){
  for(int round=0;round<100;round++)@autoreleasepool{
   CB *c=[CB new];NSUInteger off;
   for(int i=0;i<32;i++)assert(xe_pack_buffer((id)c,(id)d,1024,&off));
   assert(c->handlers.count==1);
   if(round%2)[c finish];
   [c release];
  }
 });
 assert(!g_stat_tmp_inflight_bytes);
 puts("PASS sizes=16384, threads=8, batches=800, failure/throw/abandon");
 [d release];
}}
