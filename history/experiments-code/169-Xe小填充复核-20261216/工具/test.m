#import "common.h"
#include <stdatomic.h>
#include <mach/mach_time.h>
static atomic_uint allocations,releases;
static int fail;
@interface Buffer:NSObject { @public void *p; NSUInteger n; id device; }
@end
@implementation Buffer
-(void*)contents{return p;}
-(id)device{return device;}
-(void)dealloc{free(p);atomic_fetch_add(&releases,1);[super dealloc];}
@end
@interface Device:NSObject
@end
@implementation Device
-(id)newBufferWithLength:(NSUInteger)n options:(NSUInteger)opts{
 if(fail==1)return nil;
 Buffer *b=[Buffer new];b->n=n;b->device=self;
 if(fail!=2)b->p=malloc(n);
 atomic_fetch_add(&allocations,1);return b;
}
@end
static __thread unsigned want;
static __thread int bench;
static void copycheck(id enc,SEL c,id srcObj,NSUInteger so,id dstObj,NSUInteger off,NSUInteger n){
 Buffer *src=srcObj,*dst=dstObj;
 assert(src->device==dst->device && so+n<=src->n && n && ((so-off)&63)==4);
 if(bench)return;
 unsigned char *v=(unsigned char*)src->p+so;
 for(NSUInteger j=0;j<n;j++)assert(v[j]==((want>>(8*(j&3)))&255));
}
static void run(id dev,unsigned count,unsigned colors,int verify){
 @autoreleasepool{
 Buffer *dst=[Buffer new];dst->device=dev;
 bench=!verify;
 for(unsigned i=0;i<count;i++){
  unsigned value=1+i%colors;want=value*0x01010101u;
  assert(xe_fill_as_copy(dst,(id)dst,NSMakeRange((i/colors)%64,1+(i*137)%4096),want));
 }
 [dst release];
 }
}
int main(int argc,char **argv){@autoreleasepool{
 Device *a=[Device new],*b=[Device new];g_igblit=[Buffer class];g_b2b=(IMP)copycheck;
 if(argc==1){
#ifdef CANDIDATE
  fail=1;assert(!xe_byte_source((id)a,1));fail=2;assert(!xe_byte_source((id)a,1));fail=0;
#endif
  dispatch_apply(8,dispatch_get_global_queue(QOS_CLASS_DEFAULT,0),^(size_t i){run(i%2?a:b,255*64,255,1);});
  Buffer *dst=[Buffer new];dst->device=a;
  for(unsigned i=0;i<64;i++)for(unsigned j=0;j<4;j++){
    NSUInteger lengths[]={4095,4096,4097,65537};
    want=(i+1)*0x01010101u;
    assert(xe_fill_as_copy(dst,(id)dst,NSMakeRange(i,lengths[j]),want));
  }
  want=0;assert(xe_fill_as_copy(dst,(id)dst,NSMakeRange(11,4096),want));
  want=0xabcdef01;assert(xe_fill_as_copy(dst,(id)dst,NSMakeRange(12,4096),want));
  [dst release];puts("130560 concurrent calls, 256 boundary calls, zero and mixed pattern passed");
 }else{
   unsigned colors=atoi(argv[1]);
   for(unsigned j=0;j<5;j++){
    uint64_t t=mach_absolute_time();
    dispatch_apply(4,dispatch_get_global_queue(QOS_CLASS_DEFAULT,0),^(size_t i){run(a,1024,colors,0);});
    printf("%u %u %llu %u\n",colors,j,mach_absolute_time()-t,atomic_load(&allocations));
   }
 }
}}
