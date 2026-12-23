#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <objc/runtime.h>
#import <os/lock.h>
#include <assert.h>
#include <stdbool.h>
#include <time.h>
#include INPUT
static int live,fail;
@interface Buf:NSObject {
@public void* owner; uint32_t data[(XE_PAT_LEN+64)/4];
}
@end
@implementation Buf
-(void*)contents {return fail==2?NULL:data;}
-(void)dealloc {__atomic_fetch_sub(&live,1,__ATOMIC_RELAXED);[super dealloc];}
@end
@interface Dev:NSObject
@end
@implementation Dev
-(id)newBufferWithLength:(NSUInteger)n options:(NSUInteger)o {
 assert(n==XE_PAT_LEN+64); if(fail==1)return nil;
 Buf *b=[Buf new]; __atomic_fetch_add(&live,1,__ATOMIC_RELAXED);
 b->owner=self;memset(b->data,0xa5,n);return b;
}
@end
static void test(id dev,uint32_t v,int thorough){
 BOOL recycle=YES;
 BOOL borrowed=NO;
#ifdef NEW
 Buf*b=(Buf*)xe_pattern_for_copy(dev,v,1024,NO,&recycle,&borrowed);
 if(borrowed)assert(!v && b==(Buf*)xe_zero_ready(dev));
#else
 Buf*b=(Buf*)xe_pattern_acquire(dev,v,1024,NO,&recycle);
#endif
 assert(!recycle);
 if(fail){assert(!b);return;}
 assert(b && b->owner==dev && b->data[0]==v && b->data[sizeof(b->data)/4-1]==v);
 if(thorough)for(int i=0;i<sizeof(b->data)/4;i++)assert(b->data[i]==v);
 if(!borrowed)[b release];
}
int main(int argc,char**argv){@autoreleasepool{
 id*dev=calloc(10,sizeof(id));for(int j=0;j<10;j++)dev[j]=[Dev new];
 assert(!xe_pattern_acquire(nil,0,42,NO,NULL));
#ifdef NEW
 for(fail=1;fail<=2;fail++)test(dev[0],0,0);
 fail=0;assert(live==0);
#endif
 dispatch_queue_t pool=dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0);
 dispatch_apply(8,pool,^(size_t j){test(dev[0],0,1);});
 assert(live==1);
 for(int j=1;j<8;j++)test(dev[j],0,1);
 assert(live==8);
 for(int i=0;i<4;i++)test(dev[8+i%2],0,1);
 assert(live==8);
 dispatch_apply(8,pool,^(size_t j){
  for(int i=0;i<128;i++)test(dev[(i+j)%8],i%2?0:i%64+1,1);
 });
 assert(live==8*33);
 int reps=argc>1?atoi(argv[1]):10000;
 for(int n=1;n<=8;n*=2){
   uint64_t start=clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
   dispatch_apply(n,pool,^(size_t j){for(int i=0;i<reps;i++)test(dev[0],0,0);});
   uint64_t end=clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
   printf("%s %d %.3f\n",INPUT,n,n*reps*1e3/(end-start));
 }
 for(int j=0;j<8;j++){
  XeDevBlitCache*dc=&g_dev_caches[j];[dc->patZero release];
  for(int k=0;k<dc->patCount;k++)[dc->pats[k].buf release];
 }
 assert(!live);
 for(int j=0;j<10;j++)[dev[j] release];free(dev);
}}
