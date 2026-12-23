#include <assert.h>
#include <unistd.h>
static dispatch_semaphore_t entered,go;
static int calls,waits,freed,fallback,generated;
@interface Fake : NSObject {
 @public int mode,creates; BOOL waited; Fake *dev;
}
@end
static void generate(id obj,SEL sel,id t){__atomic_add_fetch(&generated,1,__ATOMIC_RELAXED);}
@implementation Fake
-(id)newCommandQueue{
 __atomic_add_fetch(&creates,1,__ATOMIC_RELAXED);
 if(mode==1){dispatch_semaphore_signal(entered);dispatch_semaphore_wait(go,DISPATCH_TIME_FOREVER);}
 if(mode==2)return nil;
 Fake *q=[Fake new];q->dev=self;return q;
}
-(id)newTextureWithDescriptor:(MTLTextureDescriptor*)d{
 if(d.storageMode==MTLStorageModePrivate)return nil;
 Fake *t=[Fake new];t->dev=self;return t;
}
-(id)device{return dev;}
-(NSUInteger)width{return dev->mode==6?3:4;}
-(NSUInteger)height{return 8;}
-(NSUInteger)mipmapLevelCount{return 3;}
-(NSUInteger)sampleCount{return 1;}
-(NSUInteger)arrayLength{return 1;}
-(MTLTextureType)textureType{return MTLTextureType2D;}
-(MTLPixelFormat)pixelFormat{return MTLPixelFormatRGBA8Unorm;}
-(void)replaceRegion:(MTLRegion)r mipmapLevel:(NSUInteger)m withBytes:(void*)p bytesPerRow:(NSUInteger)b{assert(p&&b==16);}
-(id)commandBuffer{Fake *cb=[[Fake new] autorelease];cb->dev=dev;return cb;}
-(id)blitCommandEncoder{return self;}
-(void)generateMipmapsForTexture:(id)t{
 if(dev->mode>=5)w_gen_mip(self,_cmd,t);
}
-(void)endEncoding{}
-(void)commit{__atomic_add_fetch(&calls,1,__ATOMIC_RELAXED);}
-(void)waitUntilCompleted{waited=YES;__atomic_add_fetch(&waits,1,__ATOMIC_RELAXED);}
-(MTLCommandBufferStatus)status{assert(waited);return dev->mode==3?MTLCommandBufferStatusError:MTLCommandBufferStatusCompleted;}
-(NSError*)error{assert(waited);return dev->mode==4?[NSError errorWithDomain:@"mock" code:1 userInfo:nil]:nil;}
@end
static id orig(id s,SEL c,void *ptr,NSUInteger len,id block,id d,NSUInteger off,NSUInteger bpr){
 ++fallback;((void(^)(void*,NSUInteger))block)(ptr,len);return nil;
}
static int fallback3;
static id orig3(id s,SEL c,void *ptr,NSUInteger len,id d,NSUInteger off,NSUInteger bpr){
 __atomic_add_fetch(&fallback3,1,__ATOMIC_RELAXED);return nil;
}
static char data[128];
static MTLTextureDescriptor *desc(void){
 MTLTextureDescriptor *d=[[MTLTextureDescriptor new] autorelease];d.width=4;d.height=8;d.mipmapLevelCount=3;d.textureType=MTLTextureType2D;d.pixelFormat=MTLPixelFormatRGBA8Unorm;return d;
}
static id copyMip(Fake *dev){return nc_copia_mip(dev,data,desc(),0,16);}
int main(void){@autoreleasepool{
 g_nc4=(IMP)orig;g_gen_mip=(IMP)generate;g_igblit=[Fake class];
 for(int i=0;i<=6;i++){
  if(i==1)continue;
  Fake *dev=[Fake new];dev->mode=i;
  int f=freed,b=fallback;
  id t=w_nc4(dev,NULL,data,sizeof(data),^(void *p,NSUInteger len){assert(p==data&&len==128);++freed;},desc(),0,16);
  BOOL rejected=i==2 || (FIX && i>=3);
  assert((t==nil)==rejected && fallback==b+rejected);
  if(t)assert(freed==f);
  [t release];assert(freed==f+1);
  if(i==2){dev->mode=0;id retry=copyMip(dev);assert(retry && dev->creates==2);[retry release];}
  [dev release];
 }
 assert(generated==0 && g_stat_mipfix_fallbacks==2);
 Fake *warm=[Fake new],*slow=[Fake new],*many=[Fake new];
 [copyMip(warm) release];slow->mode=1;
 entered=dispatch_semaphore_create(0);go=dispatch_semaphore_create(0);
 dispatch_group_t group=dispatch_group_create();
 dispatch_queue_t queue=dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0);
 dispatch_group_async(group,queue,^{@autoreleasepool{[copyMip(slow) release];}});
 assert(!dispatch_semaphore_wait(entered,dispatch_time(DISPATCH_TIME_NOW,NSEC_PER_SEC)));
 dispatch_semaphore_t done=dispatch_semaphore_create(0);
 dispatch_group_async(group,queue,^{@autoreleasepool{[copyMip(warm) release];dispatch_semaphore_signal(done);}});
 long blocked=dispatch_semaphore_wait(done,dispatch_time(DISPATCH_TIME_NOW,150*NSEC_PER_MSEC));
 dispatch_semaphore_signal(go);
 assert(!dispatch_group_wait(group,dispatch_time(DISPATCH_TIME_NOW,NSEC_PER_SEC)));
 assert(!!blocked==!FIX);
 dispatch_apply(2000,queue,^(size_t j){@autoreleasepool{id t=copyMip(many);assert(t);[t release];}});
 assert(many->creates==1 && warm->creates==1 && slow->creates==1 && waits==calls && waits==2009);
 printf("fix=%d blocked=%d fallbacks=%d releases=%d waits=%d queue creations for 2000=%d PASS\n",FIX,!!blocked,fallback,freed,waits,many->creates);
 g_nc3=(IMP)orig3;
 Fake *failed=[Fake new];failed->mode=5;
 dispatch_apply(1000,queue,^(size_t j){@autoreleasepool{
  id tex=w_nc3(j%2?failed:many,NULL,data,sizeof(data),desc(),0,16);
  assert((tex==nil)==(FIX && j%2));[tex release];
#if FIX
  assert(xe_mip_owner==NULL);
#endif
 }});
 assert(fallback3==500*FIX && failed->creates==1 && waits==calls && waits==3009);
 printf("mixed direct fallback=%d waits=%d PASS\n",fallback3,waits);
 [failed release];
 [warm release];[slow release];[many release];
}return 0;}
